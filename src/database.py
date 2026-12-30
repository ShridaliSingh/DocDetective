"""All database access lives here.

Works on PostgreSQL (production, set DATABASE_URL) and SQLite (local default).
Every function that touches a chat takes user_id and filters by it, so one user
can never read or change another user's data.
"""
import os
from functools import lru_cache

import numpy as np
from sqlalchemy import (Column, ForeignKey, Index, Integer, LargeBinary, MetaData, String,
                        Table, Text, UniqueConstraint, create_engine, event, func, select)
from sqlalchemy.exc import IntegrityError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_URL = "sqlite:///" + os.path.join(BASE_DIR, "..", "database", "docdetective.db")

metadata = MetaData()

users = Table("users", metadata,
    Column("user_id", Integer, primary_key=True),
    Column("username", String(80), nullable=False, unique=True),
    Column("password", Text, nullable=False))  # a hash, never the plain password

sessions = Table("sessions", metadata,
    Column("session_id", Integer, primary_key=True),
    Column("user_id", ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True),
    Column("session_name", Text))

history = Table("history", metadata,
    Column("history_id", Integer, primary_key=True),
    Column("user_id", ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("session_id", ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
    Column("question", Text, nullable=False),
    Column("answer", Text, nullable=False),
    Column("feedback", Text),
    Index("ix_history_session", "session_id", "history_id"))

# status: processing -> ready | failed, or removed by the user.
# history_id: the question the file was sent with. Empty = attached but not sent yet.
documents = Table("documents", metadata,
    Column("document_id", Integer, primary_key=True),
    Column("session_id", ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False, index=True),
    Column("filename", Text, nullable=False),
    Column("status", String(20), nullable=False),
    Column("error", Text),
    Column("history_id", ForeignKey("history.history_id", ondelete="SET NULL")))

# The embedding is stored next to its text, so the FAISS index can always be rebuilt.
chunks = Table("chunks", metadata,
    Column("chunk_id", Integer, primary_key=True),
    Column("document_id", ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False),
    Column("position", Integer, nullable=False),
    Column("content", Text, nullable=False),
    Column("embedding", LargeBinary, nullable=False),
    UniqueConstraint("document_id", "position"))


@lru_cache(maxsize=1)
def engine():
    url = os.getenv("DATABASE_URL") or DEFAULT_URL
    # Hosts hand out postgres:// or postgresql://; SQLAlchemy needs the driver name too.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    eng = create_engine(url, pool_pre_ping=True)
    if eng.dialect.name == "sqlite":
        @event.listens_for(eng, "connect")
        def _enforce_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
    return eng


def create_tables():
    metadata.create_all(engine())


# ---------- users ----------
def add_user(username, password_hash):
    """Returns the new user_id, or None if the username is taken.

    Relies on the UNIQUE constraint instead of checking first, so two people
    signing up with the same name at the same moment cannot both succeed.
    """
    try:
        with engine().begin() as db:
            result = db.execute(users.insert().values(username=username, password=password_hash))
            return result.inserted_primary_key[0]
    except IntegrityError:
        return None


def get_user(username):
    with engine().connect() as db:
        return db.execute(select(users.c.user_id, users.c.username, users.c.password)
                          .where(users.c.username == username)).first()


# ---------- chat sessions ----------
def add_session(user_id):
    with engine().begin() as db:
        return db.execute(sessions.insert().values(user_id=user_id)).inserted_primary_key[0]


def owns_session(user_id, session_id):
    with engine().connect() as db:
        return db.execute(select(sessions.c.session_id).where(
            sessions.c.session_id == session_id, sessions.c.user_id == user_id)).first() is not None


def get_session_ids(user_id):
    """Newest first. Chats with no messages and no documents are hidden."""
    has_history = select(history.c.history_id).where(history.c.session_id == sessions.c.session_id).exists()
    has_document = select(documents.c.document_id).where(
        documents.c.session_id == sessions.c.session_id, documents.c.status != "removed").exists()
    with engine().connect() as db:
        return db.execute(select(sessions.c.session_id, sessions.c.session_name)
                          .where(sessions.c.user_id == user_id, has_history | has_document)
                          .order_by(sessions.c.session_id.desc())).all()


def update_session_name(user_id, session_id, session_name):
    with engine().begin() as db:
        result = db.execute(sessions.update().where(
            sessions.c.session_id == session_id, sessions.c.user_id == user_id)
            .values(session_name=session_name))
        return result.rowcount == 1


# ---------- questions and answers ----------
def add_history(user_id, session_id, question, answer):
    with engine().begin() as db:
        return db.execute(history.insert().values(user_id=user_id, session_id=session_id,
                                                  question=question, answer=answer)).inserted_primary_key[0]


def get_session_history(user_id, session_id):
    with engine().connect() as db:
        return db.execute(select(history.c.question, history.c.answer, history.c.feedback, history.c.history_id)
                          .where(history.c.user_id == user_id, history.c.session_id == session_id)
                          .order_by(history.c.history_id)).all()


def add_feedback(user_id, history_id, feedback):
    with engine().begin() as db:
        result = db.execute(history.update().where(
            history.c.history_id == history_id, history.c.user_id == user_id).values(feedback=feedback))
        return result.rowcount == 1


# ---------- documents and their chunks ----------
def add_document(session_id, filename):
    with engine().begin() as db:
        return db.execute(documents.insert().values(
            session_id=session_id, filename=filename, status="processing")).inserted_primary_key[0]


def count_documents(session_id):
    with engine().connect() as db:
        return db.execute(select(func.count()).select_from(documents).where(
            documents.c.session_id == session_id, documents.c.status != "removed")).scalar_one()


def get_documents(session_id):
    with engine().connect() as db:
        return db.execute(select(documents.c.document_id, documents.c.filename, documents.c.status,
                                 documents.c.error, documents.c.history_id)
                          .where(documents.c.session_id == session_id, documents.c.status != "removed")
                          .order_by(documents.c.document_id)).all()


def remove_document(session_id, document_id):
    """Deletes a document's chunks and hides it. Only for files that were not sent yet.

    The empty row stays on purpose. SQLite can give a deleted row's id to the next
    document, and a background job still reading the removed file would then save
    its text under the wrong document.
    """
    with engine().begin() as db:
        result = db.execute(documents.update().where(
            documents.c.document_id == document_id, documents.c.session_id == session_id,
            documents.c.history_id.is_(None), documents.c.status != "removed").values(status="removed", filename=""))
        if result.rowcount == 1:
            db.execute(chunks.delete().where(chunks.c.document_id == document_id))
        return result.rowcount == 1


def mark_sent(document_ids, history_id):
    """Remembers which question the waiting files were sent with, so the chat can show them there."""
    with engine().begin() as db:
        db.execute(documents.update().where(
            documents.c.document_id.in_(document_ids), documents.c.status == "ready",
            documents.c.history_id.is_(None)).values(history_id=history_id))


def save_chunks(document_id, texts, vectors):
    """Marks the document ready and saves every chunk in ONE transaction:
    either all of it is stored, or none of it is.
    Does nothing if the user removed the document while it was being read."""
    vectors = np.asarray(vectors, dtype="float32")
    rows = [{"document_id": document_id, "position": i, "content": text, "embedding": vectors[i].tobytes()}
            for i, text in enumerate(texts)]
    with engine().begin() as db:
        updated = db.execute(documents.update().where(
            documents.c.document_id == document_id, documents.c.status == "processing").values(status="ready"))
        if updated.rowcount == 1:
            db.execute(chunks.insert(), rows)


def fail_document(document_id, error):
    with engine().begin() as db:
        db.execute(documents.update().where(
            documents.c.document_id == document_id, documents.c.status == "processing")
            .values(status="failed", error=error))


def fail_interrupted_documents():
    """Called at startup: anything still 'processing' was cut off by a restart."""
    with engine().begin() as db:
        db.execute(documents.update().where(documents.c.status == "processing")
                   .values(status="failed", error="Processing was interrupted. Please upload the file again."))


def load_chunks(session_id):
    """Returns (list of texts, (n, dim) float32 array) for all ready documents in a chat.
    Each text starts with its file name, so the LLM knows which file it is reading."""
    with engine().connect() as db:
        rows = db.execute(select(documents.c.filename, chunks.c.content, chunks.c.embedding)
                          .join(documents, documents.c.document_id == chunks.c.document_id)
                          .where(documents.c.session_id == session_id, documents.c.status == "ready")
                          .order_by(documents.c.document_id, chunks.c.position)).all()
    if not rows:
        return [], None
    return [f"[{r.filename}]\n{r.content}" for r in rows], np.vstack([np.frombuffer(r.embedding, dtype="float32") for r in rows])
