import logging
import re

from chunker import chunks
from embedder import embed
from extractor import extract
from llm import llm_call
from prompt import notes_prompt, web_prompt
from retriever import retrieve
from vectorstore import build
from websearch import webresult

log = logging.getLogger(__name__)
K = 10            # most chunks given to the LLM
MAX_TURNS = 6     # most past question-answer pairs given to the LLM

# The free Groq plan rejects a request of more than 8000 tokens. Symbols and formulas
# use far more tokens than plain English, so these limits leave plenty of room.
MAX_NOTES_CHARS = 6000
MAX_WEB_CHARS = 2000
MAX_PAST_CHARS = 3000

# How the LLM tells us that the files do not have the answer (see prompt.py).
NOT_FOUND = re.compile(r"^\W*NOT_FOUND\b[^\w\n]*(.*)$", re.M)

# Two kinds of question that only the student's own files can answer. The prompt also says not to
# search the web for them, but the LLM does not always obey, so the rule is enforced in code.
# 1. When an exam is: another college's date could make a student miss an exam.
EXAM = re.compile(r"\b(exam\w*|mid-?sem\w*|mid-?term\w*|end-?sem\w*|compres?|quiz\w*|viva)\b", re.I)
WHEN = re.compile(r"\b(when|dates?|schedule\w*|timetable|deadline|venue|room)\b", re.I)
# 2. What a file says: "what does my practice set ask", "in this pdf", "according to the handout".
FILE = re.compile(r"\b(does|do|did|in|from|according to)\s+("
                  r"(my|our|this|these)\s+([\w-]+\s+){0,3}(notes?|files?|documents?|pdfs?|handouts?|slides?|ppts?)"
                  r"|(my|our|this|these|the)\s+(pdf|handout|slides|ppt|question paper|(practice|problem|question) (set|sheet|paper)))\b", re.I)


def read_text(path):
    # PostgreSQL text columns reject NUL characters, which some PDFs contain.
    return extract(path).replace("\x00", "")


def fit(texts, max_chars):
    """Keeps texts from the start of the list for as long as they fit."""
    kept, used = [], 0
    for text in texts:
        used += len(text)
        if used > max_chars:
            break
        kept.append(text)
    return kept


def recent(texts):
    """The newest few that fit, back in their original order."""
    newest_first = [text[:MAX_PAST_CHARS] for text in texts[::-1][:MAX_TURNS]]
    return fit(newest_first, MAX_PAST_CHARS)[::-1]


class AnswerUnavailable(Exception):
    """The LLM gave no answer. The message is safe to show to the user."""


def explain(error):
    status = getattr(error, "status_code", None)
    if status == 413:
        return "This question needs more text than the free AI plan allows. Try a shorter question."
    if status == 429:
        return "The free AI limit has been reached. Please wait a minute and try again."
    return "The AI service is not responding right now. Please try again later."


def chunk_and_embed(path):
    """One file -> (list of chunk texts, matching embeddings)."""
    texts = chunks(read_text(path))
    return texts, (embed(texts) if texts else None)


def process_document(paths):
    """Used by the terminal version: everything stays in memory."""
    texts = []
    for path in paths:
        texts.extend(chunks(read_text(path)))
    if not texts:
        return None, []
    return build(embed(texts)), texts


def ask_llm(text):
    try:
        return llm_call(text)
    except Exception as error:
        log.warning("LLM call failed", exc_info=True)
        raise AnswerUnavailable(explain(error)) from error


def split_answer(answer):
    """-> (what the files say, web search query for what is missing or None if nothing is)."""
    marker = NOT_FOUND.search(answer)
    if marker is None:
        return answer, None
    return answer[:marker.start()].strip(), marker.group(1).strip(' "*<>`.')


def process_question(ques_str, index, chunks_list, history, feedback) -> str:
    """history and feedback are lists of strings, oldest first.

    Step 1 asks the LLM with the student's files only. Step 2, a web search and a second
    LLM call, runs only if the files did not have the answer. The two sources are never in
    the same prompt, and this code writes the "from the web" label, not the LLM.
    """
    relevant = fit(retrieve(ques_str, index, chunks_list, K), MAX_NOTES_CHARS)  # best match first
    from_files, query = split_answer(ask_llm(notes_prompt(
        ques_str, relevant, "\n\n".join(recent(history)), "\n\n".join(recent(feedback)))))
    if query is None:
        return from_files

    from_files = from_files or ("I couldn't find this in your files." if chunks_list
                                else "This chat has no files yet, so I can't answer from your notes.")
    if query.upper() == "NONE":
        return from_files

    if EXAM.search(ques_str) and WHEN.search(ques_str):
        return from_files + ("\n\nPlease check your official timetable. I don't search the web for exam dates, "
                             "because it could show another college's.")

    if FILE.search(ques_str):
        return from_files

    query = query or ques_str
    try:
        web_text = webresult(query)[:MAX_WEB_CHARS]
    except Exception:
        log.warning("Web search failed", exc_info=True)
        return from_files + "\n\nI also tried the web, but the search is not working right now."
    from_web, nothing = split_answer(ask_llm(web_prompt(ques_str, query, web_text)))
    if nothing is not None or not web_text:
        return from_files + "\n\nI also searched the web, but found no clear answer."
    return f"{from_files}\n\n**From the web, not your files:**\n{from_web}"
