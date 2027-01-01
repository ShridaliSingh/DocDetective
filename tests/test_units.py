import os

import numpy as np
import pptx
import pymupdf
import pytest

import embedder
from chunker import chunks
from extractor import extract
from retriever import numbered
from vectorstore import build, search


@pytest.mark.parametrize("length,count", [(0, 0), (1, 1), (1000, 1), (1001, 2), (1800, 2), (1801, 3), (5000, 6)])
def test_chunk_count(length, count):
    assert len(chunks("a" * length)) == count


def test_chunks_overlap_and_lose_nothing():
    text = "".join(chr(97 + i % 26) for i in range(4321))
    parts = chunks(text)
    assert all(a[800:] == b[:200] for a, b in zip(parts, parts[1:]))
    assert parts[0] + "".join(p[200:] for p in parts[1:]) == text


def test_search_returns_nearest_first_and_never_minus_one():
    index = build(np.eye(3, 384, dtype="float32"))
    result = search(index, np.eye(1, 384, k=1, dtype="float32"), k=10)
    assert result[0] == 1 and sorted(result) == [0, 1, 2]


def test_extract_pdf(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page().insert_text((50, 50), "hello from a pdf")
    pdf.save(tmp_path / "a.pdf")
    assert "hello from a pdf" in extract(str(tmp_path / "a.pdf"))


def test_extract_pptx_with_a_table(tmp_path):
    slides = pptx.Presentation()
    slide = slides.slides.add_slide(slides.slide_layouts[5])
    slide.shapes.title.text = "Results"
    slide.shapes.add_table(1, 1, 0, 0, 100, 100).table.cell(0, 0).text = "marks 95"
    slides.save(tmp_path / "a.pptx")
    text = extract(str(tmp_path / "a.pptx"))
    assert "Results" in text and "marks 95" in text


def test_fit_keeps_the_best_and_recent_keeps_the_newest():
    from pipeline import fit, recent
    assert fit(["a" * 4, "b" * 4, "c" * 4], 8) == ["a" * 4, "b" * 4]
    assert recent([str(n) for n in range(9)]) == ["3", "4", "5", "6", "7", "8"]
    assert recent(["old" * 900, "new" * 900]) == ["new" * 900]
    assert recent(["short", "x" * 9000]) == ["x" * 3000]      # a very long answer is cut, not dropped


SHEET = ["[handout.pdf]\n1. Aim\n2. Text Book:\nT1: Computational Geometry", "[handout.pdf]\nmore about books",
         "[set.pdf]\n1. Relativity [10 marks]\n(a) Derive it.", "[set.pdf]\n2. Metrics\n[10 marks]\n(a) Derive the metric",
         "[set.pdf]\n(b) Find its inverse. 2.5 is a number", "[set.pdf]\n12. Last one [5 marks]"]


@pytest.mark.parametrize("question", ["tell me about the ques 2", "Q2", "solve question no. 2", "explain problem 2 please",
                                      "the 2nd question", "what is the second ques"])
def test_a_question_is_found_by_its_number(question):
    # The exam question comes before the book list, although the book list is numbered too.
    assert numbered(question, SHEET, range(6)) == [3, 4, 0, 1]


@pytest.mark.parametrize("question", ["what is the Quest 2", "what happened in 2023", "explain metrics", "question 7"])
def test_no_number_lookup_when_none_is_asked_for_or_none_exists(question):
    assert numbered(question, SHEET, range(6)) == []


def test_a_file_named_in_the_question_comes_first():
    assert numbered("second question in the handout", SHEET, range(6)) == [0, 1, 3, 4]


def test_number_lookup_does_not_confuse_2_with_12():
    assert numbered("ques 12", SHEET, range(6)) == [5]


def test_the_real_embedding_model():
    """All other tests use a fake model. This one loads the real one, as the server does."""
    try:
        files = embedder.model_files()
    except Exception:
        if os.getenv("CI"):
            raise               # GitHub always has internet, so a failed download is a real failure there
        pytest.skip("no internet to download the model")
    vectors = embedder.Model(*files).encode(["When is the final exam?", "The last test is on Friday.", "word " * 2000])
    assert vectors.shape == (3, 384) and vectors.dtype == "float32"
    assert abs((vectors ** 2).sum(axis=1) - 1).max() < 1e-4
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]        # similar meaning, closer vectors
