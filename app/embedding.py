"""
app/embedding.py
----------------
Dense vector embeddings with sentence-transformers.
The model is set by EMBEDDING_MODEL (default: all-MiniLM-L6-v2).
"""

from __future__ import annotations

import logging
import threading

import numpy as np

from utils.preprocessing import preprocess_for_embedding

logger = logging.getLogger("ExplainGrade.embedding")

_model = None
_model_name = None
_model_lock = threading.Lock()


def get_model_name() -> str:
    from config import get_settings

    return get_settings().embedding_model


def get_model():
    """Lazy-load the SentenceTransformer model named in settings (singleton)."""
    global _model, _model_name
    name = get_model_name()
    with _model_lock:
        if _model is None or _model_name != name:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model: %s", name)
            _model = SentenceTransformer(name)
            _model_name = name
    return _model


def get_embedding_dimension() -> int:
    return int(get_model().get_sentence_embedding_dimension())


def get_embedding(text: str) -> np.ndarray:
    """Normalised embedding for one text (zero vector for empty input)."""
    if not text or not isinstance(text, str):
        return np.zeros(get_embedding_dimension(), dtype=np.float32)
    vector = get_model().encode(preprocess_for_embedding(text), normalize_embeddings=True)
    return vector.astype(np.float32)


def get_embeddings_batch(texts: list) -> np.ndarray:
    """Normalised embeddings for a list of texts, shape (N, dim)."""
    if not texts:
        return np.zeros((0, get_embedding_dimension()), dtype=np.float32)
    processed = [preprocess_for_embedding(t) for t in texts]
    vectors = get_model().encode(
        processed, normalize_embeddings=True, batch_size=32, show_progress_bar=False
    )
    return vectors.astype(np.float32)
