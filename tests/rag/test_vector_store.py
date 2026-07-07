import numpy as np
import pytest

import rag.vector_store as vector_store_module
from rag.vector_store import VectorStore

faiss = pytest.importorskip("faiss")


def test_vector_store_adds_and_retrieves_ranked_chunks(monkeypatch):
    def fake_batch_embeddings(texts):
        vectors = []
        for text in texts:
            if "photosynthesis" in text.lower():
                vectors.append([1.0, 0.0, 0.0])
            else:
                vectors.append([0.0, 1.0, 0.0])
        return np.array(vectors, dtype=np.float32)

    def fake_query_embedding(text):
        return np.array([1.0, 0.0, 0.0], dtype=np.float32)

    monkeypatch.setattr(vector_store_module, "get_embeddings_batch", fake_batch_embeddings)
    monkeypatch.setattr(vector_store_module, "get_embedding", fake_query_embedding)

    store = VectorStore(dimension=3)
    add_result = store.add_document(
        chunks=[
            "Photosynthesis converts sunlight into glucose.",
            "Mitochondria release energy from food.",
        ],
        source="teacher-notes.txt",
        document_id="doc-1",
    )

    results = store.search("How do plants make food?", limit=1)

    assert add_result["chunks_added"] == 2
    assert store.count == 2
    assert results[0]["document_id"] == "doc-1"
    assert results[0]["source"] == "teacher-notes.txt"
    assert "Photosynthesis" in results[0]["text"]
    assert results[0]["score"] == 1.0
