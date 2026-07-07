"""
app/similarity.py
-----------------
Computes semantic similarity between embeddings.
Also manages the FAISS index for reference answer retrieval.
"""

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity as sk_cosine
from app.embedding import get_embedding, get_embeddings_batch


# ─────────────────────────────────────────────
# Cosine Similarity
# ─────────────────────────────────────────────

def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """
    Compute cosine similarity between two embedding vectors.

    Args:
        vec_a: First embedding (1-D).
        vec_b: Second embedding (1-D).

    Returns:
        Float in [0, 1].
    """
    if vec_a is None or vec_b is None:
        return 0.0
    # Reshape for sklearn
    sim = sk_cosine(vec_a.reshape(1, -1), vec_b.reshape(1, -1))
    return float(sim[0][0])


def similarity_to_score(similarity: float, scale: float = 10.0) -> float:
    """
    Map cosine similarity [0, 1] → score [0, scale].
    Applies a slight non-linear stretch to reward high similarity more.
    """
    # Clamp to [0, 1]
    similarity = max(0.0, min(1.0, similarity))
    # Non-linear mapping: emphasize upper range
    score = (similarity ** 0.8) * scale
    return round(score, 2)


# ─────────────────────────────────────────────
# FAISS Index Management
# ─────────────────────────────────────────────

class FAISSIndex:
    """
    Manages a FAISS flat L2 index for reference answer storage and retrieval.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index = _new_faiss_index(dimension)   # Inner product (cosine on normalized vecs)
        self.documents: list = []    # Parallel list of stored texts

    def add_documents(self, texts: list) -> None:
        """
        Encode and add a list of reference texts to the FAISS index.

        Args:
            texts: List of reference answer strings.
        """
        if not texts:
            return
        embeddings = get_embeddings_batch(texts)
        # faiss requires float32 contiguous array
        embeddings = np.ascontiguousarray(embeddings, dtype=np.float32)
        self.index.add(embeddings)
        self.documents.extend(texts)
        print(f"[FAISS] Added {len(texts)} documents. Total: {self.index.ntotal}")

    def search(self, query_text: str, top_k: int = 3) -> list:
        """
        Retrieve the top-k most similar reference answers.

        Args:
            query_text: The student answer to look up.
            top_k: Number of results to return.

        Returns:
            List of dicts with keys: 'text', 'score', 'rank'.
        """
        if self.index.ntotal == 0:
            return []

        query_vec = get_embedding(query_text)
        query_vec = np.ascontiguousarray(query_vec.reshape(1, -1), dtype=np.float32)

        k = min(top_k, self.index.ntotal)
        distances, indices = self.index.search(query_vec, k)

        results = []
        for rank, (dist, idx) in enumerate(zip(distances[0], indices[0])):
            if idx < len(self.documents):
                results.append({
                    "rank": rank + 1,
                    "text": self.documents[idx],
                    "score": float(dist),   # inner product = cosine for normalized vecs
                })
        return results

    def reset(self) -> None:
        """Clear the index."""
        self.index = _new_faiss_index(self.dimension)
        self.documents = []


# Module-level shared index instance
_shared_index = None


def get_shared_index() -> FAISSIndex:
    """Return the module-level shared FAISS index."""
    global _shared_index
    if _shared_index is None:
        _shared_index = FAISSIndex()
    return _shared_index


def _new_faiss_index(dimension: int):
    try:
        import faiss
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'faiss-cpu'. Install project requirements first."
        ) from exc

    return faiss.IndexFlatIP(dimension)


if __name__ == "__main__":
    idx = FAISSIndex()
    refs = [
        "Photosynthesis converts sunlight into glucose using CO2 and water.",
        "Newton's second law states F equals ma.",
        "DNA is a double helix made of nucleotides.",
    ]
    idx.add_documents(refs)
    results = idx.search("Plants make food using light energy", top_k=2)
    for r in results:
        print(r)
