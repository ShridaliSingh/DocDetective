import io
import logging
import os
import sys
import tempfile
import uuid
from functools import wraps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file, session
from flask_limiter import Limiter
from gtts import gTTS
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

import database as db
import jobs
from index_store import index_store
from pipeline import AnswerUnavailable, process_question

ALLOWED = {".pptx", ".docx", ".txt", ".pdf"}
MAX_UPLOAD_MB = 20
MAX_FILES_PER_CHAT = 20
MAX_QUESTION_CHARS = 4000
UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), "docdetective_uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]  # fail at startup rather than run without one
app.config.update(
    MAX_CONTENT_LENGTH=MAX_UPLOAD_MB * 1024 * 1024,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
)
# Render sits in front of the app; this makes the visitor's real IP visible for rate limits.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)


def who():
    return f"user:{session['user_id']}" if session.get("user_id") else f"ip:{request.remote_addr}"


# Counts live in memory, which is correct only while the app runs as one process (see Dockerfile).
limiter = Limiter(who, app=app, storage_uri="memory://")

db.create_tables()
db.fail_interrupted_documents()


# ---------- helpers ----------
def error(message, status):
    return jsonify({"success": False, "error": message}), status


def logged_in():
    """The login cookie lives in the browser, so it can outlive the account it was made for,
    for example after the database is replaced. Then its user_id could belong to someone else,
    so the account is checked on every request."""
    user = db.get_user(session["username"]) if session.get("user_id") else None
    if user is None or user.user_id != session["user_id"]:
        session.clear()
        return False
    return True


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not logged_in():
            return error("Please log in again.", 401)
        return view(*args, **kwargs)
    return wrapper


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text_field(name):
    value = body().get(name)
    return value.strip() if isinstance(value, str) else ""


def owned_session(value):
    """Returns the chat id as an int if it belongs to the logged-in user, else None."""
    try:
        session_id = int(value)
    except (TypeError, ValueError):
        return None
    if not 0 < session_id < 2**31:
        return None
    return session_id if db.owns_session(session["user_id"], session_id) else None


@app.errorhandler(413)
def too_large(_):
    return error(f"Files can be at most {MAX_UPLOAD_MB} MB in total.", 413)


@app.errorhandler(429)
def too_many(_):
    return error("Too many requests. Please wait a minute and try again.", 429)


# ---------- pages and accounts ----------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/healthz")
def health():
    return jsonify({"status": "ok"})


@app.route("/login", methods=["POST"])
@limiter.limit("10 per minute")
def login():
    session.clear()
    password = body().get("password")
    user = db.get_user(text_field("username"))
    # One message for both cases, so the login form does not confirm which half was wrong.
    if user is None or not isinstance(password, str) or not check_password_hash(user.password, password):
        return jsonify({"success": False, "error": "Incorrect username or password"})
    session["user_id"], session["username"] = user.user_id, user.username
    return jsonify({"success": True, "username": user.username})


@app.route("/signin", methods=["POST"])
@limiter.limit("10 per minute")
def signin():
    session.clear()
    username, password = text_field("username"), body().get("password")
    if not username or len(username) > 80 or not isinstance(password, str) or not password:
        return jsonify({"success": False, "error": "Enter a username (up to 80 characters) and a password"})
    user_id = db.add_user(username, generate_password_hash(password))
    if user_id is None:
        return jsonify({"success": False, "error": "Username already exists"})
    session["user_id"], session["username"] = user_id, username
    return jsonify({"success": True, "username": username})


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})


@app.route("/check-session")
def check_session():
    if logged_in():
        return jsonify({"success": True, "username": session["username"]})
    return jsonify({"success": False})


# ---------- chats ----------
@app.route("/user-sessions")
@login_required
def user_sessions():
    return jsonify([{"session_id": s.session_id, "session_name": s.session_name}
                    for s in db.get_session_ids(session["user_id"])])


@app.route("/new_session", methods=["POST"])
@login_required
def new_session():
    return jsonify({"new_session_id": db.add_session(session["user_id"])})


@app.route("/session_history/<session_id>")
@login_required
def session_history(session_id):
    session_id = owned_session(session_id)
    if session_id is None:
        return error("Chat not found.", 404)
    return jsonify({"history": [list(row) for row in db.get_session_history(session["user_id"], session_id)]})


@app.route("/update_session_name", methods=["POST"])
@login_required
def update_sess_name():
    session_id, name = owned_session(body().get("session_id")), text_field("session_name")[:100]
    if session_id is None:
        return error("Chat not found.", 404)
    if not name:
        return error("The name cannot be empty.", 400)
    return jsonify({"success": db.update_session_name(session["user_id"], session_id, name)})


# ---------- documents ----------
@app.route("/upload", methods=["POST"])
@login_required
@limiter.limit("20 per minute")
def upload():
    """Saves the files and returns at once; jobs.py reads and embeds them in the background."""
    session_id = owned_session(request.form.get("session_id"))
    if session_id is None:
        return error("Chat not found.", 404)

    documents, rejected = [], []
    room = MAX_FILES_PER_CHAT - db.count_documents(session_id)
    for file in request.files.getlist("files"):
        name = os.path.basename((file.filename or "").replace("\\", "/")).replace("\x00", "")
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED or len(documents) >= room:
            rejected.append(name)
            continue
        # Stored under a random name: the user's filename never becomes part of a path.
        path = os.path.join(UPLOAD_FOLDER, uuid.uuid4().hex + ext)
        file.save(path)
        document_id = db.add_document(session_id, name)
        jobs.submit(document_id, session_id, path)
        documents.append({"document_id": document_id, "filename": name})
    return jsonify({"documents": documents, "rejected_names": rejected}), 202


@app.route("/documents/<session_id>")
@login_required
def list_documents(session_id):
    session_id = owned_session(session_id)
    if session_id is None:
        return error("Chat not found.", 404)
    return jsonify([{"document_id": d.document_id, "filename": d.filename, "status": d.status, "error": d.error,
                     "history_id": d.history_id}
                    for d in db.get_documents(session_id)])


@app.route("/documents/<session_id>/<int:document_id>", methods=["DELETE"])
@login_required
def remove_document(session_id, document_id):
    session_id = owned_session(session_id)
    if session_id is None or document_id >= 2**31 or not db.remove_document(session_id, document_id):
        return error("Document not found.", 404)
    index_store.invalidate(session_id)  # the old index still contains this document
    return jsonify({"success": True})


# ---------- questions ----------
@app.route("/ask", methods=["POST"])
@login_required
@limiter.limit("15 per minute")
def ask():
    session_id, question = owned_session(body().get("session_id")), text_field("ques").replace("\x00", "")
    if session_id is None:
        return error("Chat not found.", 404)
    if not question or len(question) > MAX_QUESTION_CHARS:
        return error(f"Questions must be 1 to {MAX_QUESTION_CHARS} characters.", 400)
    documents = db.get_documents(session_id)
    if any(d.status == "processing" for d in documents):
        return error("Your document is still being read. Please try again in a moment.", 409)

    past = db.get_session_history(session["user_id"], session_id)
    index, chunks_list = index_store.get(session_id)
    try:
        answer = process_question(question, index, chunks_list,
                                  [f"Q: {p.question}\nA: {p.answer}" for p in past],
                                  [p.feedback for p in past if p.feedback])
    except AnswerUnavailable as problem:
        # Not saved, so an error message never becomes part of the chat history.
        return error(str(problem), 503)

    history_id = db.add_history(session["user_id"], session_id, question, answer)
    db.mark_sent([d.document_id for d in documents], history_id)
    name = None
    if not past:
        name = question[:30]
        db.update_session_name(session["user_id"], session_id, name)
    return jsonify({"success": True, "answer": answer, "history_id": history_id, "session_name": name})


@app.route("/feedback", methods=["POST"])
@login_required
def feedback():
    history_id, text = body().get("history_id"), text_field("feedback")[:1000]
    if not isinstance(history_id, int) or not text:
        return error("Invalid feedback.", 400)
    if not db.add_feedback(session["user_id"], history_id, text):
        return error("Answer not found.", 404)
    return jsonify({"success": True})


@app.route("/speak/<session_id>")
@login_required
@limiter.limit("10 per minute")
def speak(session_id):
    session_id = owned_session(session_id)
    past = db.get_session_history(session["user_id"], session_id) if session_id else []
    if not past:
        return error("There is no answer to read yet.", 404)
    audio = io.BytesIO()
    try:
        gTTS(text=past[-1].answer, lang="en").write_to_fp(audio)
    except Exception:
        logging.getLogger(__name__).warning("Text-to-speech failed", exc_info=True)
        return error("Text-to-speech is unavailable right now.", 503)
    audio.seek(0)
    return send_file(audio, mimetype="audio/mpeg")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 7860)), debug=False)
