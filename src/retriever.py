import re

from embedder import embed
from vectorstore import search

NAME = r"(?:q|ques|question|prob|problem|exercise)s?"
WORD = NAME + r"\s*\.?\s*(?:no\s*\.?|number|#)?\s*"
ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]
ASKED = [re.compile(rf"\b{WORD}(\d{{1,3}})\b", re.I),                    # "ques 2", "Q2", "question no. 2"
         re.compile(rf"\b(\d{{1,3}})(?:st|nd|rd|th)\s+{NAME}\b", re.I),   # "2nd question"
         re.compile(rf"\b({'|'.join(ORDINALS)})\s+{NAME}\b", re.I)]       # "second ques"
MAX_NUMBERED = 3


def asked_number(ques_str):
    for pattern in ASKED:
        match = pattern.search(ques_str)
        if match:
            word = match.group(1).lower()
            return str(ORDINALS.index(word) + 1) if word in ORDINALS else word
    return None


def names_file(ques_str, chunk):
    """True if the question mentions the chunk's file, such as "practice" for [Practice_questions.pdf]."""
    name = re.match(r"\[(.+?)\.\w+\]\n", chunk)
    words = re.findall(r"[a-z]{4,}", name.group(1).lower()) if name else []
    return any(word in ques_str.lower() for word in words if word not in ("ques", "question", "questions"))


def numbered(ques_str, chunks_list, order):
    """Finds "question 2" by its number, because embeddings compare meaning and a number has almost none.

    order is every chunk position, best match first. Returns the positions of the chunks
    where that question starts, each followed by the next chunk in case the question continues there.
    """
    number = asked_number(ques_str)
    if number is None:
        return []
    start = re.compile(rf"^\s*(?:(?:{WORD})?{number}\s*[.):](?!\d)|{WORD}{number}\b)", re.I | re.M)
    found = [(i, start.search(chunks_list[i])) for i in order]
    found = [(i, chunks_list[i][match.end():]) for i, match in found if match]
    # Book lists and tables are numbered too. A file named in the question goes first,
    # then text that looks like an exam question.
    found.sort(key=lambda item: (not names_file(ques_str, chunks_list[item[0]]),
                                 not re.search(r"\(a\)|\bmarks\b|\?", item[1])))
    result = []
    for i, _ in found[:MAX_NUMBERED]:
        result += [i, i + 1] if i + 1 < len(chunks_list) else [i]
    return result


def retrieve(ques_str, index, chunks_list, k):
    if index is None:
        return []
    order = search(index, embed([ques_str]), len(chunks_list))
    best = dict.fromkeys(numbered(ques_str, chunks_list, order) + order)   # keeps the order, drops repeats
    return [chunks_list[i] for i in list(best)[:k]]
