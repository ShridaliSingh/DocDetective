"""The real app runs in these tests. Only the three things that need the internet
or a large download are faked: the embedding model, Groq and Tavily."""
import io
import os
import sys
import time

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "flask_app"), os.path.join(ROOT, "src")]
os.environ["SECRET_KEY"] = "test"
if os.getenv("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    import tempfile
    os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")

import embedder
import pipeline


class FakeModel:
    """Counts words into 384 slots, so texts that share words end up close together."""
    calls = 0

    def encode(self, texts):
        FakeModel.calls += 1
        out = np.zeros((len(texts), 384), dtype="float32")
        for row, text in enumerate(texts):
            for word in text.lower().split():
                out[row, sum(map(ord, word)) % 384] += 1
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


embedder.get_model = lambda: FakeModel()
pipeline.webresult = lambda question: "web text"

import app as web
import database


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    database.metadata.drop_all(database.engine())
    database.create_tables()
    web.index_store.__init__()
    web.limiter.reset()
    prompts = []
    monkeypatch.setattr(pipeline, "llm_call", lambda text: (prompts.append(text), "fake answer")[1])
    yield prompts


@pytest.fixture
def prompts(clean):
    return clean


class User:
    def __init__(self, name):
        self.http = web.app.test_client()
        assert self.http.post("/signin", json={"username": name, "password": "pw"}).json["success"]

    def chat(self):
        return self.http.post("/new_session", json={}).json["new_session_id"]

    def upload(self, chat, text, name="notes.txt", wait=True):
        data = text if isinstance(text, bytes) else text.encode()
        response = self.http.post("/upload", data={"session_id": chat, "files": (io.BytesIO(data), name)})
        while wait and any(d["status"] == "processing" for d in self.documents(chat)):
            time.sleep(0.01)
        return response

    def documents(self, chat):
        return self.http.get(f"/documents/{chat}").json

    def ask(self, chat, question="hello"):
        return self.http.post("/ask", json={"session_id": chat, "ques": question})


@pytest.fixture
def alice():
    return User("alice")


@pytest.fixture
def bob():
    return User("bob")
