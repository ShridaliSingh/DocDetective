"""Keeps the most recently used FAISS indexes in memory.

The database is the source of truth. This is only a cache: if an index is not
here (server restarted, or it was evicted), it is rebuilt from the saved
embeddings, without running the embedding model again.
"""
import threading
from collections import OrderedDict

from database import load_chunks
from vectorstore import build


class IndexStore:
    def __init__(self, max_items=20):
        self.max_items = max_items
        self._items = OrderedDict()   # session_id -> (index, chunks_list)
        self._versions = {}           # session_id -> how many times it was invalidated
        self._lock = threading.Lock()

    def get(self, session_id):
        with self._lock:
            if session_id in self._items:
                self._items.move_to_end(session_id)  # mark as recently used
                return self._items[session_id]
            version = self._versions.get(session_id, 0)

        # Slow part, done outside the lock so other chats are not blocked.
        chunks_list, vectors = load_chunks(session_id)
        item = (None if vectors is None else build(vectors), chunks_list)

        with self._lock:
            # Skip caching if a new document arrived while we were loading.
            if self._versions.get(session_id, 0) == version:
                self._items[session_id] = item
                self._items.move_to_end(session_id)
                while len(self._items) > self.max_items:
                    self._items.popitem(last=False)  # drop the least recently used
        return item

    def invalidate(self, session_id):
        with self._lock:
            self._items.pop(session_id, None)
            self._versions[session_id] = self._versions.get(session_id, 0) + 1


index_store = IndexStore()
