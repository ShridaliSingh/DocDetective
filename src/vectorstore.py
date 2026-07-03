import faiss

def build(vector): 
    obj = faiss.IndexFlatL2(384) # creating an empty container
    obj.add(vector) #filling container with (vectors-(size= (k,384)))
    return obj #faiss storage obj

def search(obj, ques_vector, k):
    distance , index = obj.search(ques_vector, k) #size of each - (1,k)
    return index[0] #list of similar k indices 







