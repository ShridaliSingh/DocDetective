from extractor import extract
from chunker import chunks
from embedder import embed 
from vectorstore import build
from retriever import retrieve
from websearch import webresult
from prompt import prompt
from llm import llm_call
from memory import get_feedback , get_history

chunks_list = []
faiss_indices = None
K = 10

def process_document(doc_path_list) -> list:
    #accepts a list of file paths, returns text_chunks and faiss indices
    global faiss_indices
    raw_text = []

    for path in doc_path_list:
        raw_text.append(extract(path))

    # str of raw text of all docs
    raw_text_str = "\n\n ".join(raw_text)

    # list of chunks of raw text 
    chunks_list.extend(chunks(raw_text_str))

    #vector 2d numpy array of chunks list 
    vectors = embed(chunks_list)

    # build faiss indices for vectors 2d array
    faiss_indices = build(vectors)

    return faiss_indices, chunks_list

def process_question(ques_str , faiss_indices , chunks_list, history, feedback) -> str:
    #returns response to user ques

    #relevant chunks' list for user ques
    chunks_str = retrieve(ques_str, faiss_indices, chunks_list, K)

    #web results string for user ques
    try :
        web_result_str = webresult(ques_str)
    except:
        web_result_str = ""

    #prompt for llm
    prpt = prompt(ques_str, web_result_str, chunks_str, "\n\n".join(history) , "\n\n".join(feedback))

    #llm response
    try :
        llm_ans = llm_call(prpt)
    except :
        llm_ans = "I'm currently unavailable due to rate limits. Please try again in a few minutes."

    return llm_ans










    



