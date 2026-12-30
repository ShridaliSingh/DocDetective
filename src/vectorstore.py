import faiss


def build(vectors):
    index = faiss.IndexFlatL2(vectors.shape[1])  # exact search, no approximation
    index.add(vectors)
    return index


def search(index, ques_vector, k):
    # FAISS pads the result with -1 when k is larger than the number of vectors.
    k = min(k, index.ntotal)
    _, positions = index.search(ques_vector, k)
    return [int(p) for p in positions[0]]
