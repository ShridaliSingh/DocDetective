from embedder import embed
from vectorstore import search

def retrieve(ques_str, obj, chunks_list, k):
    if obj == None:
        return []
    ques_str_array = embed([ques_str])
    index_list = search(obj,ques_str_array,k)

    chunks_str = []
    for i in index_list:
        chunks_str.append(chunks_list[i])

    return chunks_str

