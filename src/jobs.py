"""Background document processing.

Extracting and embedding a big PDF is slow, so /upload only saves the file and
queues it here. The browser polls /documents/<session_id> for the status.
"""
import logging
import os
from concurrent.futures import ThreadPoolExecutor

from database import fail_document, save_chunks
from index_store import index_store
from pipeline import chunk_and_embed

log = logging.getLogger(__name__)
# One worker on purpose: embedding is CPU and memory heavy, so files take turns.
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="documents")


def process_file(document_id, session_id, path):
    try:
        texts, vectors = chunk_and_embed(path)
        if not texts:
            fail_document(document_id, "No text found. Scanned PDFs are not supported.")
            return
        save_chunks(document_id, texts, vectors)
        index_store.invalidate(session_id)
    except Exception:
        log.exception("Could not process document %s", document_id)
        fail_document(document_id, "This file could not be read.")
    finally:
        if os.path.exists(path):
            os.remove(path)  # only the chunks are kept, never the original file


def submit(document_id, session_id, path):
    return executor.submit(process_file, document_id, session_id, path)
