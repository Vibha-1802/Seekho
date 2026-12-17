"""Cosine similarity with a multilingual Sentence Transformer, loaded on first use."""
import importlib.util
import os

import numpy as np

_model = None


def cosine(a, b):
    norm = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / norm) if norm else None


def installed():
    return importlib.util.find_spec("sentence_transformers") is not None


def similarity(first, second):
    """None when the library or model is not available."""
    global _model
    if not installed():
        return None
    try:
        if _model is None:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(os.environ.get("EMBEDDING_MODEL") or "intfloat/multilingual-e5-base")
        a, b = _model.encode([f"query: {first}", f"query: {second}"])
    except Exception as problem:
        print(f"Embedding model unavailable: {problem}")
        return None
    return cosine(a, b)
