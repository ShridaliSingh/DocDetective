chunk_size = 1000
step = 800  # so neighbouring chunks share 200 characters


def chunks(raw_text) -> list:
    raw_text = raw_text.strip()
    chunks_list = []
    for start in range(0, len(raw_text), step):
        chunks_list.append(raw_text[start : start + chunk_size])
        if start + chunk_size >= len(raw_text):
            break  # this chunk reached the end; another would only repeat its overlap
    return chunks_list
