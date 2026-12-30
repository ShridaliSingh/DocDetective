from functools import lru_cache


@lru_cache(maxsize=1)
def get_model():
    # Loaded on first use, once per process: the import and the weights are both heavy.
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("all-MiniLM-L6-v2")


def embed(chunks_list):
    """Returns a float32 numpy array of shape (n, 384)."""
    return get_model().encode(chunks_list)
