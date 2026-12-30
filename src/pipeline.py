import logging

from chunker import chunks
from embedder import embed
from extractor import extract
from llm import llm_call
from prompt import prompt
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


def process_question(ques_str, index, chunks_list, history, feedback) -> str:
    """history and feedback are lists of strings, oldest first."""
    relevant = fit(retrieve(ques_str, index, chunks_list, K), MAX_NOTES_CHARS)  # best match first

    try:
        web_text = webresult(ques_str)[:MAX_WEB_CHARS]
    except Exception:
        log.warning("Web search failed, answering without it", exc_info=True)
        web_text = ""

    text = prompt(ques_str, web_text, relevant,
                  "\n\n".join(recent(history)), "\n\n".join(recent(feedback)))
    try:
        return llm_call(text)
    except Exception as error:
        log.warning("LLM call failed", exc_info=True)
        raise AnswerUnavailable(explain(error)) from error
