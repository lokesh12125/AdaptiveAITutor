"""
app/embedding.py
----------------
Generates dense vector embeddings using sentence-transformers.
Model: all-MiniLM-L6-v2 (lightweight, fast, accurate).
"""

import numpy as np
from sentence_transformers import SentenceTransformer
from utils.preprocessing import preprocess_for_embedding

# Load model once at module level (cached after first load)
_MODEL_NAME = "all-MiniLM-L6-v2"
_model = None


def get_model() -> SentenceTransformer:
    """Lazy-load the SentenceTransformer model (singleton pattern)."""
    global _model
    if _model is None:
        print(f"[Embedding] Loading model: {_MODEL_NAME}")
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def get_embedding(text: str) -> np.ndarray:
    """
    Generate a normalized dense embedding for a single text.

    Args:
        text: Input string.

    Returns:
        1-D numpy array of shape (384,).
    """
    if not text or not isinstance(text, str):
        # Return zero vector on empty input
        return np.zeros(384, dtype=np.float32)

    processed = preprocess_for_embedding(text)
    model = get_model()
    embedding = model.encode(processed, normalize_embeddings=True)
    return embedding.astype(np.float32)


def get_embeddings_batch(texts: list) -> np.ndarray:
    """
    Generate normalized embeddings for a list of texts (batch mode).

    Args:
        texts: List of input strings.

    Returns:
        2-D numpy array of shape (N, 384).
    """
    if not texts:
        return np.array([])

    processed = [preprocess_for_embedding(t) for t in texts]
    model = get_model()
    embeddings = model.encode(processed, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
    return embeddings.astype(np.float32)


if __name__ == "__main__":
    text = "Photosynthesis converts light energy into chemical energy."
    emb = get_embedding(text)
    print(f"Embedding shape: {emb.shape}")
    print(f"Embedding norm: {np.linalg.norm(emb):.4f}")
