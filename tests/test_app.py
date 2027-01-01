import threading
import time

import pytest

import app as web
import database
from conftest import User
import embedder
import jobs
import pipeline


def notes_in(prompt):
    return prompt.split("\nFILES:\n")[1].split("\nEARLIER CHAT:\n")[0]


# ---------- one user can never reach another user's data ----------
def test_documents_do_not_leak_between_users(alice, bob, prompts):
    alice.upload(alice.chat(), "alice salary is 95000")
    chat = bob.chat()
    bob.upload(chat, "bob notes about cells")
    bob.ask(chat, "what is the salary")
    assert "95000" not in prompts[-1]
    assert "cells" in notes_in(prompts[-1])


def test_documents_do_not_leak_between_chats_of_one_user(alice, prompts):
    first, second = alice.chat(), alice.chat()
    alice.upload(first, "chapter one mitochondria")
    alice.ask(second, "mitochondria")
    assert "mitochondria" not in notes_in(prompts[-1])


def test_other_users_chats_are_off_limits(alice, bob):
    chat = alice.chat()
    alice.upload(chat, "private")
    answer_id = alice.ask(chat).json["history_id"]
    assert bob.ask(chat).status_code == 404
    assert bob.http.get(f"/session_history/{chat}").status_code == 404
    assert bob.http.get(f"/documents/{chat}").status_code == 404
    assert bob.http.get(f"/speak/{chat}").status_code == 404
    assert bob.upload(chat, "x", wait=False).status_code == 404
    assert bob.http.post("/update_session_name", json={"session_id": chat, "session_name": "HACKED"}).status_code == 404
    assert bob.http.post("/feedback", json={"history_id": answer_id, "feedback": "bad"}).status_code == 404
    assert alice.http.get("/user-sessions").json[0]["session_name"] == "hello"


def test_an_old_login_does_not_open_someone_elses_account():
    old = User("alice")                             # user 1 in the old database
    database.metadata.drop_all(database.engine())   # the database is replaced, the cookie is not
    database.create_tables()
    assert old.http.get("/check-session").json == {"success": False}

    old = User("alice")
    database.metadata.drop_all(database.engine())
    database.create_tables()
    bob = User("bob")                               # now bob is user 1
    chat = bob.chat()
    bob.ask(chat, "my private question")
    assert old.http.get(f"/session_history/{chat}").status_code == 401
    assert old.http.post("/new_session", json={}).status_code == 401
    assert bob.http.get(f"/session_history/{chat}").status_code == 200


def test_login_is_required():
    visitor = web.app.test_client()
    assert visitor.post("/ask", json={"session_id": 1, "ques": "hi"}).status_code == 401
    assert visitor.post("/upload").status_code == 401
    assert visitor.get("/user-sessions").status_code == 401


# ---------- a restart loses nothing ----------
def test_chat_continues_after_restart_without_embedding_again(alice, prompts):
    chat = alice.chat()
    alice.upload(chat, "the exam is on friday")
    web.index_store.__init__()                 # what a restart does to memory
    calls = type(embedder.get_model()).calls
    assert alice.ask(chat, "when is the exam").status_code == 200
    assert "friday" in notes_in(prompts[-1])
    assert type(embedder.get_model()).calls == calls + 1  # only the question was embedded


def test_interrupted_document_is_marked_failed(alice):
    chat = alice.chat()
    database.add_document(chat, "big.pdf")
    database.fail_interrupted_documents()
    assert alice.documents(chat)[0]["status"] == "failed"


def test_cache_drops_the_least_recently_used_chat(alice):
    web.index_store.__init__(max_items=2)
    a, b, c = alice.chat(), alice.chat(), alice.chat()
    for chat in (a, b, a, c):
        web.index_store.get(chat)
    assert list(web.index_store._items) == [a, c]


# ---------- uploads ----------
def test_upload_returns_before_processing_finishes(alice, monkeypatch):
    release = threading.Event()
    real = jobs.chunk_and_embed
    monkeypatch.setattr(jobs, "chunk_and_embed", lambda path: (release.wait(5), real(path))[1])
    chat = alice.chat()
    assert alice.upload(chat, "slow file", wait=False).status_code == 202
    assert alice.documents(chat)[0]["status"] == "processing"
    assert alice.ask(chat).status_code == 409
    release.set()
    alice.upload(chat, "another")
    assert [d["status"] for d in alice.documents(chat)] == ["ready", "ready"]


def test_adding_a_second_file_keeps_the_first(alice, prompts):
    chat = alice.chat()
    alice.upload(chat, "alpha topic", "a.txt")
    alice.ask(chat, "alpha")
    alice.upload(chat, "beta topic", "b.txt")
    alice.ask(chat, "topic")
    assert notes_in(prompts[-1]).count("alpha") == 1 and "beta" in notes_in(prompts[-1])


def test_bad_files(alice):
    chat = alice.chat()
    assert alice.upload(chat, "x", "virus.exe").json["rejected_names"] == ["virus.exe"]
    alice.upload(chat, b"not really a pdf", "broken.pdf")
    alice.upload(chat, "   ", "empty.txt")
    assert [d["status"] for d in alice.documents(chat)] == ["failed", "failed"]


def test_path_in_filename_is_ignored(alice):
    chat = alice.chat()
    alice.upload(chat, "text", "../../app.txt")
    assert alice.documents(chat)[0]["filename"] == "app.txt"


def test_text_with_nul_characters_is_saved(alice):
    chat = alice.chat()
    alice.upload(chat, "abc\x00def")
    assert alice.documents(chat)[0]["status"] == "ready"


def test_too_large_upload_is_refused(alice, monkeypatch):
    monkeypatch.setitem(web.app.config, "MAX_CONTENT_LENGTH", 1000)
    assert alice.upload(alice.chat(), "x" * 5000, wait=False).status_code == 413


def test_removed_document_is_no_longer_used(alice, prompts):
    chat = alice.chat()
    alice.upload(chat, "alpha topic", "a.txt")
    alice.upload(chat, "beta topic", "b.txt")
    web.index_store.get(chat)                   # an index with both files is in memory
    first = alice.documents(chat)[0]["document_id"]
    assert alice.http.delete(f"/documents/{chat}/{first}").status_code == 200
    alice.ask(chat, "topic")
    assert "alpha" not in notes_in(prompts[-1]) and "beta" in notes_in(prompts[-1])
    assert len(database.load_chunks(chat)[0]) == 1      # its chunks are gone too
    assert alice.http.delete(f"/documents/{chat}/{first}").status_code == 404


def test_other_users_documents_cannot_be_removed(alice, bob):
    chat, bobs = alice.chat(), bob.chat()
    alice.upload(chat, "private")
    document = alice.documents(chat)[0]["document_id"]
    assert bob.http.delete(f"/documents/{chat}/{document}").status_code == 404
    assert bob.http.delete(f"/documents/{bobs}/{document}").status_code == 404
    assert len(alice.documents(chat)) == 1


def test_document_removed_while_it_is_being_read(alice, monkeypatch):
    release, real = threading.Event(), jobs.chunk_and_embed
    monkeypatch.setattr(jobs, "chunk_and_embed", lambda path: (release.wait(5), real(path))[1])
    chat = alice.chat()
    alice.upload(chat, "removed text", wait=False)
    document = alice.documents(chat)[0]["document_id"]
    assert alice.http.delete(f"/documents/{chat}/{document}").status_code == 200
    alice.upload(chat, "kept text", "b.txt", wait=False)    # queued while the first is still being read
    release.set()
    while any(d["status"] == "processing" for d in alice.documents(chat)):
        time.sleep(0.01)
    assert [(d["filename"], d["status"]) for d in alice.documents(chat)] == [("b.txt", "ready")]
    assert database.load_chunks(chat)[0] == ["[b.txt]\nkept text"]


def test_file_belongs_to_the_question_it_was_sent_with(alice, prompts, monkeypatch):
    chat = alice.chat()
    alice.upload(chat, "alpha topic", "a.txt")

    def down(_):
        raise RuntimeError("down")
    with monkeypatch.context() as broken:
        broken.setattr(pipeline, "llm_call", down)
        assert alice.ask(chat, "topic").status_code == 503
    assert alice.documents(chat)[0]["history_id"] is None       # no answer, so not sent

    first = alice.ask(chat, "topic").json["history_id"]
    alice.upload(chat, "beta topic", "b.txt")
    assert [d["history_id"] for d in alice.documents(chat)] == [first, None]
    second = alice.ask(chat, "topic").json["history_id"]
    assert [d["history_id"] for d in alice.documents(chat)] == [first, second]
    assert "alpha" in notes_in(prompts[-1]) and "beta" in notes_in(prompts[-1])
    assert [row[3] for row in alice.http.get(f"/session_history/{chat}").json["history"]] == [first, second]


def test_sent_document_cannot_be_removed(alice):
    chat = alice.chat()
    alice.upload(chat, "text")
    alice.ask(chat)
    document = alice.documents(chat)[0]["document_id"]
    assert alice.http.delete(f"/documents/{chat}/{document}").status_code == 404
    assert len(database.load_chunks(chat)[0]) == 1


def test_chat_with_only_a_removed_document_is_hidden(alice):
    chat = alice.chat()
    alice.upload(chat, "text")
    alice.http.delete(f"/documents/{chat}/{alice.documents(chat)[0]['document_id']}")
    assert alice.http.get("/user-sessions").json == []


# ---------- questions ----------
def test_history_and_feedback_reach_the_llm_readable(alice, prompts):
    chat = alice.chat()
    answer_id = alice.ask(chat, "first question").json["history_id"]
    alice.http.post("/feedback", json={"history_id": answer_id, "feedback": "too long"})
    alice.ask(chat, "second question")
    assert "Q: first question\nA: fake answer" in prompts[-1]
    assert "too long" in prompts[-1].split("FEEDBACK FROM THE STUDENT")[1]


def test_failed_answer_is_not_saved(alice, monkeypatch):
    def down(_):
        raise RuntimeError("rate limit")
    monkeypatch.setattr(pipeline, "llm_call", down)
    chat = alice.chat()
    assert alice.ask(chat).status_code == 503
    assert alice.http.get(f"/session_history/{chat}").json["history"] == []


@pytest.mark.parametrize("status,words", [(413, "more text"), (429, "limit"), (500, "not responding")])
def test_the_user_sees_why_the_ai_failed(alice, monkeypatch, status, words):
    def down(_):
        problem = RuntimeError("secret details")
        problem.status_code = status
        raise problem
    monkeypatch.setattr(pipeline, "llm_call", down)
    message = alice.ask(alice.chat()).json["error"]
    assert words in message and "secret" not in message


def test_prompt_stays_small_however_much_there_is_to_send(alice, prompts, monkeypatch):
    monkeypatch.setattr(pipeline, "llm_call", lambda text: (prompts.append(text), "long answer " * 200)[1])
    chat = alice.chat()
    alice.upload(chat, "topic word " * 5000)
    for number in range(8):
        alice.ask(chat, f"topic number {number}")
    size = len(prompts[-1]) - len(pipeline.notes_prompt("", [], "", ""))
    assert size < 6000 + 3000 + 200
    assert "topic number 6" in prompts[-1] and "topic number 0" not in prompts[-1]


@pytest.fixture
def ai(monkeypatch):
    """Plays the LLM and the web: ai.files and ai.web are its two answers."""
    class AI:
        files, web, results, prompts, searches = "", "a web answer", "w" * 50000, [], []

        def answer(self, prompt):
            self.prompts.append(prompt)
            return self.web if "WEB RESULTS for" in prompt else self.files

        def search(self, query):
            self.searches.append(query)
            if self.results is None:
                raise RuntimeError("no internet")
            return self.results
    fake = AI()
    fake.prompts, fake.searches = [], []
    monkeypatch.setattr(pipeline, "llm_call", fake.answer)
    monkeypatch.setattr(pipeline, "webresult", fake.search)
    return fake


def test_answer_in_the_files_never_touches_the_web(alice, ai):
    ai.files = "It is on 12 December."
    chat = alice.chat()
    alice.upload(chat, "exam 12 December", "handout.txt")
    assert alice.ask(chat, "exam date?").json["answer"] == "It is on 12 December."
    assert ai.searches == [] and len(ai.prompts) == 1
    assert "[handout.txt]\nexam 12 December" in notes_in(ai.prompts[0])


def test_web_answer_is_always_labelled_and_kept_apart_from_the_files(alice, ai):
    ai.files = "NOT_FOUND: who won the 2022 world cup"
    chat = alice.chat()
    alice.upload(chat, "secret note")
    answer = alice.ask(chat, "who won?").json["answer"]
    assert answer == "I couldn't find this in your files.\n\n**From the web, not your files:**\na web answer"
    assert ai.searches == ["who won the 2022 world cup"]
    assert "www" not in ai.prompts[0] and "secret note" not in ai.prompts[1]
    assert len(ai.prompts[1]) < 2000 + 1500      # the web text is cut


def test_partial_answer_keeps_what_the_files_say(alice, ai):
    ai.files = "Your notes only define it.\n\nNOT_FOUND: uses of X"
    answer = alice.ask(alice.chat(), "define X and its uses").json["answer"]
    assert answer.startswith("Your notes only define it.\n\n**From the web")


def test_things_only_the_files_can_know_are_not_searched(alice, ai):
    ai.files = "NOT_FOUND: NONE"
    chat = alice.chat()
    assert "no files yet" in alice.ask(chat, "exam date?").json["answer"]
    alice.upload(chat, "something else")
    assert alice.ask(chat, "exam date?").json["answer"] == "I couldn't find this in your files."
    assert ai.searches == []


@pytest.mark.parametrize("question,searched", [
    ("what are data mining exam dates", False), ("When is the midsem?", False), ("compre date", False),
    ("who won the world cup", True), ("when was the first computer built", True), ("how do I prepare for an exam", True)])
def test_exam_dates_are_never_searched_even_if_the_llm_asks_to(alice, ai, question, searched):
    ai.files = "NOT_FOUND: some search"
    answer = alice.ask(alice.chat(), question).json["answer"]
    assert bool(ai.searches) == searched and ("official timetable" in answer) != searched


@pytest.mark.parametrize("question,searched", [
    ("What does my practice set ask about polar coordinates?", False), ("what do my notes say about X", False),
    ("the second ques in this practice question pdf", False), ("according to the handout, who teaches it", False),
    ("my notes don't cover sorting, explain it", True), ("what is stored in the file system", True),
    ("is 2 in the set of primes", True)])
def test_what_a_file_says_is_never_searched_even_if_the_llm_asks_to(alice, ai, question, searched):
    ai.files = "Not there.\nNOT_FOUND: some search"
    answer = alice.ask(alice.chat(), question).json["answer"]
    assert bool(ai.searches) == searched and (answer == "Not there.") != searched


def test_web_problems_are_said_honestly(alice, ai):
    ai.files, ai.web = "NOT_FOUND: x", "NOT_FOUND"
    chat = alice.chat()
    assert "found no clear answer" in alice.ask(chat).json["answer"]
    ai.results = None
    assert "not working" in alice.ask(chat).json["answer"]


def test_bad_input_gets_a_clear_error_not_a_crash(alice):
    chat = alice.chat()
    assert alice.ask(chat, "  ").status_code == 400
    assert alice.ask(chat, "x" * 5000).status_code == 400
    assert alice.ask("abc").status_code == 404
    assert alice.ask(10**20).status_code == 404
    assert alice.http.post("/ask", data="not json").status_code == 404


def test_rate_limit(alice, bob):
    chat = alice.chat()
    codes = [alice.ask(chat).status_code for _ in range(16)]
    assert codes == [200] * 15 + [429]
    assert bob.ask(bob.chat()).status_code == 200   # limits are per user


# ---------- accounts ----------
def test_accounts(alice):
    visitor = web.app.test_client()
    assert not visitor.post("/signin", json={"username": "alice", "password": "x"}).json["success"]
    assert not visitor.post("/login", json={"username": "alice", "password": "wrong"}).json["success"]
    assert visitor.post("/login", json={"username": "alice", "password": "pw"}).json["success"]
    assert database.get_user("alice").password != "pw"


def test_same_username_at_the_same_moment():
    barrier, results = threading.Barrier(5), []

    def signup():
        barrier.wait()
        results.append(database.add_user("same", "hash"))
    threads = [threading.Thread(target=signup) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(r is not None for r in results) == 1
