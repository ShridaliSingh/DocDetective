chunk_size = 1000
step = 800

def chunks(raw_text) -> list:
    chunks_list = []
    for start in range(0, len(raw_text), step):
        chnk = raw_text[start : start + chunk_size]
        chunks_list.append(chnk)
    
    return chunks_list
