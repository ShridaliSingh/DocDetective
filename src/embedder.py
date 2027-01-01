"""Turns text into embeddings with all-MiniLM-L6-v2.

The model runs on ONNX Runtime instead of PyTorch. It is the same model with the same
weights, but PyTorch needs more memory than a small server has.
"""
from functools import lru_cache

import numpy as np

REPO = "sentence-transformers/all-MiniLM-L6-v2"
MAX_TOKENS = 256    # the model was made for texts up to this length, the rest is cut


class Model:
    def __init__(self, model_path, tokenizer_path):
        import onnxruntime
        from tokenizers import Tokenizer
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False    # do not keep spare memory between texts
        options.intra_op_num_threads = 1        # the server has a fraction of one CPU
        self.session = onnxruntime.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(tokenizer_path)
        self.tokenizer.enable_truncation(MAX_TOKENS)
        self.tokenizer.no_padding()

    def encode(self, texts):
        """Returns a float32 numpy array of shape (n, 384).

        One text at a time: on one CPU it is as fast as a batch, and needs much less memory."""
        return np.array([self._encode(text) for text in texts], dtype="float32")

    def _encode(self, text):
        ids = np.array([self.tokenizer.encode(text).ids], dtype="int64")
        words = self.session.run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids),
                                        "token_type_ids": np.zeros_like(ids)})[0][0]
        mean = words.mean(axis=0)               # one vector per word -> one vector for the text
        return mean / np.linalg.norm(mean)      # scaled to length 1


def model_files():
    """Downloads the model the first time. After that, the files are already on disk."""
    from huggingface_hub import hf_hub_download
    return hf_hub_download(REPO, "onnx/model.onnx"), hf_hub_download(REPO, "tokenizer.json")


@lru_cache(maxsize=1)
def get_model():
    # Loaded on first use, once per process.
    return Model(*model_files())


def embed(chunks_list):
    """Returns a float32 numpy array of shape (n, 384)."""
    return get_model().encode(chunks_list)
