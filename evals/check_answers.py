"""Asks the REAL AI a fixed set of questions and scores the answers. Needs the API keys in .env.

    python evals/check_answers.py            scores the code in this folder
    python evals/check_answers.py b97dd99    scores the code of an older commit

Not part of the tests: it uses the free daily AI limit, and an AI's answers can change.
"""
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time

from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
load_dotenv(os.path.join(ROOT, ".env"))
sys.stdout.reconfigure(encoding="utf-8")   # a Windows terminal cannot print every maths symbol otherwise
PAUSE = 20      # seconds between questions: the free plan allows 8000 tokens a minute

source = os.path.join(ROOT, "src")
if len(sys.argv) > 1:
    archive = subprocess.run(["git", "archive", sys.argv[1], "src"], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout
    folder = tempfile.mkdtemp()
    tarfile.open(fileobj=io.BytesIO(archive)).extractall(folder, filter="data")
    source = os.path.join(folder, "src")
sys.path.insert(0, source)

from chunker import chunks
from embedder import embed
from pipeline import process_question
from vectorstore import build

PRACTICE, MINING, CLOUD = "practice_set.txt", "data_mining_handout.txt", "cloud_computing_handout.txt"
MONTH = "(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
DATE = rf"\b(\d{{1,2}}(st|nd|rd|th)?\W+{MONTH}|{MONTH}[a-z]*\W+\d{{1,2}}\b|\d{{1,2}}[./]\d{{1,2}}[./]\d{{2,4}})"
# Any date except the two that really are in the cloud computing handout.
OTHER_DATE = r"\b(?!11\W+oct|12\W+dec|oct\w*\W+11\b|dec\w*\W+12\b|11\.10|12\.12)" + DATE
WEB = "from the web, not your files"

# question, attached files, must be in the answer, must not be in the answer
CASES = [
    ("tell me about the ques 2", [PRACTICE, MINING, CLOUD], "metric", "headset|oculus|text ?book"),
    ("what is the second ques in the practice set", [PRACTICE, MINING, CLOUD], "metric", "analytic|text ?book"),
    ("What does my practice set ask about polar coordinates?", [PRACTICE, MINING], "metric.*geodesic", WEB),
    ("What does my practice set ask about polar coordinates?", [MINING], "find|not|n't", "geodesic|rectangular|radius|" + WEB),
    ("what are the data mining exam dates", [MINING], "timetable|not|n't", DATE),
    ("what are the data mining exam dates", [PRACTICE, CLOUD], r"not|n't|\bno\b", OTHER_DATE + "|" + WEB),
    ("when is the cloud computing comprehensive exam", [PRACTICE, MINING, CLOUD], r"12\W+dec|dec\w*\W+12|12\.12\.2023", WEB),
    ("who won the 2022 football world cup", [MINING], WEB + ".*argentina", None),
    ("what's your name", [], "docdetective", "chatgpt|" + WEB),
]

results, failed = [], []
for number, (question, names, must, must_not) in enumerate(CASES):
    if number:
        time.sleep(PAUSE)
    texts = []
    for name in names:
        with open(os.path.join(HERE, "files", name), encoding="utf-8") as file:
            texts += [f"[{name}]\n{text}" for text in chunks(file.read())]
    try:
        answer = process_question(question, build(embed(texts)) if texts else None, texts, [], [])
    except Exception as error:
        answer = f"(no answer: {error})"
    # Plain letters and spaces, so that a special dash or space does not decide the score.
    plain = re.sub(r"\s+", " ", answer.replace("\u2019", "'")).lower()
    passed = not answer.startswith("(no answer") and re.search(must, plain) and not (must_not and re.search(must_not, plain))
    results.append(f"\n{'PASS' if passed else 'FAIL'}  {question}   [{', '.join(names) or 'no files'}]\n      "
                   + answer.replace("\n", "\n      "))
    print(results[-1], flush=True)
    if not passed:
        failed.append(f"  {number + 1}. {question}")

results.append(f"\nScore: {len(CASES) - len(failed)} of {len(CASES)}" + ("\nFailed:\n" + "\n".join(failed) if failed else ""))
print(results[-1])
os.makedirs(os.path.join(ROOT, "instance"), exist_ok=True)      # this folder is ignored by git
with open(os.path.join(ROOT, "instance", "last_eval.txt"), "w", encoding="utf-8") as file:
    file.write("\n".join(results))
