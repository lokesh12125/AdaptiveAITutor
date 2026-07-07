from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from uuid import uuid4

import numpy as np

from app.embedding import get_embedding, get_embeddings_batch


@dataclass(frozen=True)
class StoredChunk:
    document_id: str
    source: str
    chunk_index: int
    text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "source": self.source,
            "chunk_index": self.chunk_index,
            "text": self.text,
        }


class VectorStore:
    """Stores embedded teacher-reference chunks in an in-memory FAISS index."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension
        self.index = _new_faiss_index(dimension)
        self.chunks: list[StoredChunk] = []

    @property
    def count(self) -> int:
        return self.index.ntotal

    def add_document(
        self,
        chunks: list[str],
        source: str,
        document_id: Optional[str] = None,
    ) -> dict[str, object]:
        cleaned_chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
        if not cleaned_chunks:
            return {
                "document_id": document_id or str(uuid4()),
                "source": source,
                "chunks_added": 0,
                "total_chunks": self.count,
            }

        document_id = document_id or str(uuid4())
        embeddings = get_embeddings_batch(cleaned_chunks)
        embeddings = np.ascontiguousarray(embeddings, dtype=np.float32)
        self.index.add(embeddings)

        start_index = len(self.chunks)
        self.chunks.extend(
            StoredChunk(
                document_id=document_id,
                source=source,
                chunk_index=start_index + offset,
                text=chunk,
            )
            for offset, chunk in enumerate(cleaned_chunks)
        )

        return {
            "document_id": document_id,
            "source": source,
            "chunks_added": len(cleaned_chunks),
            "total_chunks": self.count,
        }

    def search(self, query: str, limit: int = 5) -> list[dict[str, object]]:
        if not query.strip() or self.index.ntotal == 0:
            return []

        query_embedding = get_embedding(query)
        query_embedding = np.ascontiguousarray(query_embedding.reshape(1, -1), dtype=np.float32)

        result_count = min(max(limit, 1), self.index.ntotal)
        scores, indices = self.index.search(query_embedding, result_count)

        results: list[dict[str, object]] = []
        for rank, (score, chunk_index) in enumerate(zip(scores[0], indices[0]), start=1):
            if chunk_index < 0 or chunk_index >= len(self.chunks):
                continue

            chunk = self.chunks[chunk_index]
            results.append(
                {
                    "rank": rank,
                    "score": float(score),
                    **chunk.to_dict(),
                }
            )

        return results

    def reset(self) -> None:
        self.index = _new_faiss_index(self.dimension)
        self.chunks = []


_shared_vector_store: Optional[VectorStore] = None


def get_shared_vector_store() -> VectorStore:
    global _shared_vector_store
    if _shared_vector_store is None:
        _shared_vector_store = VectorStore()
    return _shared_vector_store


def _new_faiss_index(dimension: int):
    try:
        import faiss
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'faiss-cpu'. Install project requirements first."
        ) from exc

    return faiss.IndexFlatIP(dimension)
