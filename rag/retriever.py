from __future__ import annotations

from typing import Optional

from rag.vector_store import VectorStore, get_vector_store


class Retriever:
    """Retrieves relevant teacher-reference context from one collection."""

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        collection: Optional[str] = None,
    ) -> None:
        self.vector_store = vector_store or get_vector_store(collection)

    def retrieve(self, query: str, limit: int = 5, min_score: Optional[float] = None) -> list:
        return self.vector_store.search(query=query, limit=limit, min_score=min_score)
