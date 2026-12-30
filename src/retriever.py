from embedder import embed
from vectorstore import search


def retrieve(ques_str, index, chunks_list, k):
    if index is None:
        return []
    return [chunks_list[i] for i in search(index, embed([ques_str]), k)]
