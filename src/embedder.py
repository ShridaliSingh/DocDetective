from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

def embed(chunks_list) -> list:
    # 'vector' is a list of vectors
    vector = model.encode(chunks_list) # vector -  numpy array of (n,384) size
    return vector
