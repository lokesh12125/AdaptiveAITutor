from __future__ import annotations

from typing import Optional

from rag.vector_store import VectorStore, get_shared_vector_store


class Retriever:
    """Retrieves relevant teacher-reference context for grading explanations."""

    def __init__(self, vector_store: Optional[VectorStore] = None) -> None:
        self.vector_store = vector_store or get_shared_vector_store()

    def retrieve(self, query: str, limit: int = 5) -> list[dict[str, object]]:
        return self.vector_store.search(query=query, limit=limit)
