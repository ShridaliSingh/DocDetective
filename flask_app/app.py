import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")

from werkzeug.security import check_password_hash , generate_password_hash
from flask import Flask , render_template , jsonify , session ,send_file, request
from dotenv import load_dotenv
from gtts import gTTS
import io
from pipeline import process_document, process_question
from database import create_tables, get_user, add_user, get_session_ids, add_session, get_session_history,add_history, update_session_name, add_feedback
import logging

load_dotenv()

app = Flask(__name__)
create_tables()
app.secret_key = os.getenv("SECRET_KEY")

user_data = {}

@app.route("/") #calls index function
def index():
    return render_template("index.html")

@app.route("/check-username", methods = ["POST"])
def check_username():
    data = request.get_json()

    result_db = get_user(data["username"])
    if result_db == None:
        return jsonify({"exists" : False , "msg" : "Username available."})
    else :
        return jsonify({"exists": True, "msg" : "Username already exists."})
    

@app.route("/login", methods = ["POST"])
def login():
    session.clear()
    data = request.get_json() #data from browser (with plain password)
    
    result_db = get_user(data["username"]) #data from database
    if result_db == None:
        return jsonify({"success" : False , "error" : "Username does not exist"})
    
    user_id = result_db[0]
    username = result_db[1]
    password = result_db[2] #encrypted password
    
    if not check_password_hash(password, data["password"]): #fxn returns true/false
        return jsonify({"success" : False , "error" : "Incorrect password"})
    
    session["user_id"] = user_id
    session["username"] = username
    return jsonify({"success": True, "username" : username})

@app.route("/signin", methods = ["POST"])
def signin():
    session.clear()
    data = request.get_json() #data from browser (with plain password)
    
    result_db = get_user(data["username"]) #data from database
    if result_db == None:
        encr_password = generate_password_hash(data["password"])
        add_user(data["username"],encr_password)
    else :
        return jsonify({"success": False, "error": "Username already exists"})
    
    result_db = get_user(data["username"])
    user_id = result_db[0]
    username = result_db[1]
    
    session["user_id"] = user_id
    session["username"] = username
    return jsonify({"success": True, "username" : username})

@app.route("/logout")
def logout():
    session.clear()
    return jsonify({"success": True})

@app.route("/check-session")
def check_session():
    if session.get("user_id"):
        return jsonify({"success": True, "username": session["username"], "uploaded_files": [os.path.basename(p) for p in session.get("uploaded_files", [])]})
    else:
        
        return jsonify({"success": False}) 

@app.route("/user-sessions")
def user_sessions():
    if not session.get("user_id"):
        return jsonify([])
    
    list_tuples = get_session_ids(session["user_id"])
    sess = []
    for _ in list_tuples:
        a={}
        a["session_id"] = _[0]
        a["session_name"] = _[1]
        sess.append(a)

    return jsonify(sess)

@app.route("/new_session")
def new_session():
    if not session.get("user_id"):
        return jsonify([])
    
    list_tuples = get_session_ids(session["user_id"])

    if list_tuples == []:
        new_session_id = add_session(session["user_id"])
        session["session_id"] = new_session_id
        return jsonify({"new_session_id" : new_session_id}) 
    
    sess = 0
    for _ in list_tuples:
        if _[0] > sess:
            sess = _[0]
    
    if get_session_history(session["user_id"],sess) != []:
        new_session_id = add_session(session["user_id"])
        session["session_id"] = new_session_id
        return jsonify({"new_session_id" : new_session_id})
    else:
        session["session_id"] = sess
        return jsonify({"new_session_id" : sess})

@app.route("/upload", methods = ["POST"])
def upload():
    data = request.files.getlist("files") #list of file objects
    accepted_path= []
    rejected_names = []
    for _ in data:
        if os.path.splitext(_.filename)[1] in ['.pptx', '.docx', '.txt', '.pdf']:
            accepted_path.append(os.path.join(UPLOAD_FOLDER, _.filename))
            _.save(os.path.join(UPLOAD_FOLDER, _.filename))
        else :
            rejected_names.append(_.filename)
        
    session["uploaded_files"] = session.get("uploaded_files", []) + accepted_path #list
    session.modified = True 

    faiss_indices , chunks_list = process_document(session["uploaded_files"])
    user_data[session["user_id"]] = {"faiss_indices": faiss_indices, "chunks_list": chunks_list}

    accepted_names = [os.path.basename(names) for names in accepted_path]

    return jsonify({"accepted_names" : accepted_names, "rejected_names" : rejected_names})

@app.route("/speak")
def speak():
    try:
        history = get_session_history(session["user_id"],session["session_id"])
    except KeyError:
        return jsonify(""), 400

    if history == []:
        return jsonify(""), 400
    else :
        text =  history[-1][1] #ques,ans,feedback
        try :
            audio = gTTS(text = text, lang = "en")
            loc = io.BytesIO()
            audio.write_to_fp(loc)
            loc.seek(0)
        except ValueError:
            return jsonify(""), 400
    return send_file(loc, mimetype="audio/mpeg")
    
@app.route("/ask",methods = ["POST"])
def ask():
    data = request.get_json() #user-question
    faissi_clist = user_data.get(session["user_id"])
    if faissi_clist is None:
        fi = None
        cl = []
    else:
        fi = faissi_clist["faiss_indices"]
        cl = faissi_clist["chunks_list"]
    
    try:
        history = get_session_history(session["user_id"],session["session_id"]) #list of tuples
        q_a = []
        fb = []
        for h in history:
            q_a.append(h[0] + "  :  " + h[1])
            if h[2] != None:
                fb.append(h[2])

    except KeyError:
        return jsonify(""), 400
    
    llm_ans = process_question(data["ques"],fi,cl, "\n\n".join(q_a) , "\n\n".join(fb))

    hist_id = add_history(session["user_id"], session["session_id"] , data["ques"], llm_ans)

    #if history = null means it is the first msg of the session therefore update session name
    if history == []:
        session_name = data["ques"][0:30]
        update_session_name(session["session_id"], session_name)

    return jsonify({"answer": llm_ans, "history_id" : hist_id, "session_name": session_name if history == [] else None})

@app.route("/feedback", methods = ["POST"])
def feedback():
    data = request.get_json()
    history_id = data["history_id"]
    feedback = data["feedback"]

    add_feedback(feedback, history_id)

    return jsonify({"success" : True})

@app.route("/session_history/<session_id>")
def session_history(session_id):
    history = get_session_history(session["user_id"],session_id) #list of tuples

    return jsonify({"history" : history})

@app.route("/update_session_name", methods = ["POST"])
def update_sess_name():
    data = request.get_json()
    sessid = data["session_id"]
    sessname = data["session_name"]

    update_session_name(sessid,sessname)

    return jsonify({"success" : True})

if __name__ == "__main__":
    log = logging.getLogger('werkzeug')
    log.setLevel(logging.WARNING)
    app.run(host="0.0.0.0", port=7860, debug=False)
