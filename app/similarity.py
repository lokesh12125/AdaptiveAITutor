"""
app/similarity.py
-----------------
Semantic similarity between two embeddings.

(Reference-document retrieval lives in rag/vector_store.py. The old in-memory
FAISS index that used to live here accumulated every model answer ever graded
and leaked them into later evaluations; it has been removed.)
"""

import numpy as np


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Cosine similarity of two 1-D vectors (0.0 if either is missing or zero)."""
    if vec_a is None or vec_b is None:
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32).ravel()
    b = np.asarray(vec_b, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(a) * np.linalg.norm(b))
    if norm == 0.0:
        return 0.0
    return float(np.dot(a, b) / norm)


def similarity_to_score(similarity: float, scale: float = 10.0) -> float:
    """
    Map cosine similarity [0, 1] → score [0, scale].

    NOTE: answers on the same topic almost always score above ~0.7 with
    MiniLM embeddings, so this component varies little between good and poor
    answers. Calibrating it against graded data is planned for Phase 2.
    """
    similarity = max(0.0, min(1.0, similarity))
    return round((similarity ** 0.8) * scale, 2)
