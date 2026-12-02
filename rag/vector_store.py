"""
rag/vector_store.py
-------------------
Persistent, per-collection store of embedded teacher-reference chunks.

* Each collection (e.g. one per course: "biology", "physics-101") is isolated,
  so reference material from one course is never retrieved for another.
* A collection is saved to `VECTOR_STORE_DIR/<collection>/` (chunk metadata as
  JSON, embeddings as .npy) after every change, so indexed documents survive a
  server restart. The FAISS index is rebuilt from the saved embeddings on load.
* If the embedding model changes, saved chunks are re-embedded automatically.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional
from uuid import uuid4

import numpy as np

from app import embedding

logger = logging.getLogger("ExplainGrade.rag")

_COLLECTION_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_CHUNKS_FILE = "chunks.json"
_EMBEDDINGS_FILE = "embeddings.npy"


class InvalidCollectionError(ValueError):
    """Raised for collection names that are not safe directory names."""


def normalize_collection_name(name: Optional[str], default: str = "default") -> str:
    """Lower-case and validate a collection name (prevents path traversal)."""
    value = (name or default).strip().lower().replace(" ", "-")
    if not _COLLECTION_RE.match(value):
        raise InvalidCollectionError(
            f"Invalid collection name '{name}'. Use 1-64 letters, digits, '-' or '_'."
        )
    return value


@dataclass(frozen=True)
class StoredChunk:
    document_id: str
    source: str
    chunk_index: int
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


class VectorStore:
    """Embedded chunks for one collection, backed by a FAISS inner-product index."""

    def __init__(
        self,
        collection: str = "default",
        persist_dir: Optional[Path] = None,
        dimension: Optional[int] = None,
    ) -> None:
        self.collection = collection
        self.persist_dir = Path(persist_dir) if persist_dir else None
        self._dimension = dimension
        self._lock = threading.RLock()
        self.chunks: list = []
        self.document_hashes: dict = {}  # document_id -> sha256 of its text
        self._embeddings = np.zeros((0, self.dimension), dtype=np.float32)
        self.index = _new_faiss_index(self.dimension)
        self._file_version = None  # mtime of chunks.json when last loaded/saved
        if self.persist_dir:
            self._load()

    # ── Properties ───────────────────────────

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            self._dimension = embedding.get_embedding_dimension()
        return self._dimension

    @property
    def count(self) -> int:
        return int(self.index.ntotal)

    def documents(self) -> list:
        """One summary entry per indexed document."""
        with self._lock:
            summary: dict = {}
            for chunk in self.chunks:
                entry = summary.setdefault(
                    chunk.document_id,
                    {"document_id": chunk.document_id, "source": chunk.source, "chunk_count": 0},
                )
                entry["chunk_count"] += 1
            return list(summary.values())

    # ── Mutations ────────────────────────────

    def add_document(
        self,
        chunks: list,
        source: str,
        document_id: Optional[str] = None,
    ) -> dict:
        cleaned = [chunk.strip() for chunk in chunks if chunk and chunk.strip()]
        document_id = document_id or str(uuid4())
        content_hash = hashlib.sha256("\n\n".join(cleaned).encode("utf-8")).hexdigest()

        with self._lock:
            for existing_id, existing_hash in self.document_hashes.items():
                if existing_hash == content_hash and cleaned:
                    return {
                        "document_id": existing_id,
                        "source": source,
                        "collection": self.collection,
                        "chunks_added": 0,
                        "total_chunks": self.count,
                        "duplicate": True,
                    }

            if cleaned:
                vectors = _as_matrix(embedding.get_embeddings_batch(cleaned), self.dimension)
                start = len(self.chunks)
                self.chunks.extend(
                    StoredChunk(document_id, source, start + offset, text)
                    for offset, text in enumerate(cleaned)
                )
                self._embeddings = np.vstack([self._embeddings, vectors])
                self.index.add(vectors)
                self.document_hashes[document_id] = content_hash
                self._save()

            return {
                "document_id": document_id,
                "source": source,
                "collection": self.collection,
                "chunks_added": len(cleaned),
                "total_chunks": self.count,
                "duplicate": False,
            }

    def delete_document(self, document_id: str) -> int:
        """Remove every chunk of a document. Returns the number of chunks removed."""
        with self._lock:
            keep = [i for i, chunk in enumerate(self.chunks) if chunk.document_id != document_id]
            removed = len(self.chunks) - len(keep)
            if removed == 0:
                return 0
            kept_chunks = [self.chunks[i] for i in keep]
            self.chunks = [
                StoredChunk(c.document_id, c.source, new_index, c.text)
                for new_index, c in enumerate(kept_chunks)
            ]
            self._embeddings = self._embeddings[keep] if keep else self._embeddings[:0]
            self.document_hashes.pop(document_id, None)
            self._rebuild_index()
            self._save()
            return removed

    def reset(self) -> None:
        with self._lock:
            self.chunks = []
            self.document_hashes = {}
            self._embeddings = np.zeros((0, self.dimension), dtype=np.float32)
            self._rebuild_index()
            if self.persist_dir and self.persist_dir.exists():
                shutil.rmtree(self.persist_dir)
            self._file_version = None

    # ── Search ───────────────────────────────

    def search(self, query: str, limit: int = 5, min_score: Optional[float] = None) -> list:
        if not query or not query.strip():
            return []
        with self._lock:
            if self.index.ntotal == 0:
                return []
            query_vec = _as_matrix(embedding.get_embedding(query), self.dimension)
            k = min(max(limit, 1), self.index.ntotal)
            scores, indices = self.index.search(query_vec, k)

            results = []
            for rank, (score, idx) in enumerate(zip(scores[0], indices[0]), start=1):
                if idx < 0 or idx >= len(self.chunks):
                    continue
                if min_score is not None and float(score) < min_score:
                    continue
                results.append({
                    "rank": rank,
                    "score": round(float(score), 4),
                    "collection": self.collection,
                    **self.chunks[idx].to_dict(),
                })
            return results

    # ── Persistence ──────────────────────────

    def _current_file_version(self):
        try:
            return (self.persist_dir / _CHUNKS_FILE).stat().st_mtime_ns
        except (FileNotFoundError, TypeError):
            return None

    def reload_if_changed(self) -> None:
        """Pick up changes another process (API or worker) saved to disk."""
        if not self.persist_dir:
            return
        with self._lock:
            version = self._current_file_version()
            if version == self._file_version:
                return
            self.chunks, self.document_hashes = [], {}
            self._embeddings = np.zeros((0, self.dimension), dtype=np.float32)
            self._rebuild_index()
            self._file_version = None
            if version is not None:
                self._load()

    def _rebuild_index(self) -> None:
        self.index = _new_faiss_index(self.dimension)
        if len(self._embeddings):
            self.index.add(np.ascontiguousarray(self._embeddings, dtype=np.float32))

    def _save(self) -> None:
        if not self.persist_dir:
            return
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "collection": self.collection,
            "embedding_model": embedding.get_model_name(),
            "dimension": self.dimension,
            "document_hashes": self.document_hashes,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
        }
        tmp = self.persist_dir / (_EMBEDDINGS_FILE + ".tmp.npy")
        np.save(tmp, self._embeddings)
        os.replace(tmp, self.persist_dir / _EMBEDDINGS_FILE)
        # Write chunks.json last: its mtime is what other processes watch.
        _atomic_write_bytes(self.persist_dir / _CHUNKS_FILE, json.dumps(meta).encode("utf-8"))
        self._file_version = self._current_file_version()

    def _load(self) -> None:
        chunks_path = self.persist_dir / _CHUNKS_FILE
        embeddings_path = self.persist_dir / _EMBEDDINGS_FILE
        if not chunks_path.exists():
            return
        try:
            meta = json.loads(chunks_path.read_text(encoding="utf-8"))
            chunks = [StoredChunk(**c) for c in meta.get("chunks", [])]
            vectors = np.load(embeddings_path) if embeddings_path.exists() else None
        except Exception as exc:
            logger.error("Could not load collection '%s': %s", self.collection, exc)
            return

        stale = (
            vectors is None
            or len(vectors) != len(chunks)
            or meta.get("embedding_model") != embedding.get_model_name()
            or (len(vectors) and vectors.shape[1] != self.dimension)
        )
        if stale and chunks:
            logger.info("Re-embedding %d chunks in collection '%s'", len(chunks), self.collection)
            vectors = _as_matrix(embedding.get_embeddings_batch([c.text for c in chunks]), self.dimension)

        self.chunks = chunks
        self.document_hashes = dict(meta.get("document_hashes", {}))
        self._embeddings = (
            np.ascontiguousarray(vectors, dtype=np.float32)
            if chunks
            else np.zeros((0, self.dimension), dtype=np.float32)
        )
        self._rebuild_index()
        self._file_version = self._current_file_version()
        if stale and chunks:
            self._save()


# ─────────────────────────────────────────────
# Collection registry
# ─────────────────────────────────────────────

_stores: dict = {}
_registry_lock = threading.Lock()


def get_vector_store(collection: Optional[str] = None) -> VectorStore:
    """Return the (cached, persisted) store for a collection."""
    from config import get_settings

    settings = get_settings()
    name = normalize_collection_name(collection, default=settings.default_collection)
    with _registry_lock:
        if name not in _stores:
            _stores[name] = VectorStore(
                collection=name,
                persist_dir=Path(settings.vector_store_dir) / name,
            )
        store = _stores[name]
    store.reload_if_changed()
    return store


def get_shared_vector_store() -> VectorStore:
    """Backward-compatible alias for the default collection."""
    return get_vector_store(None)


def list_collections() -> list:
    """Names of collections that exist on disk or in memory."""
    from config import get_settings

    root = Path(get_settings().vector_store_dir)
    names = set(_stores)
    if root.exists():
        names.update(p.name for p in root.iterdir() if (p / _CHUNKS_FILE).exists())
    return sorted(names)


def clear_store_cache() -> None:
    """Forget cached stores so they are reloaded from disk (tests)."""
    with _registry_lock:
        _stores.clear()


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _as_matrix(vectors, dimension: int) -> np.ndarray:
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.size == 0:
        arr = np.zeros((0, dimension), dtype=np.float32)
    return np.ascontiguousarray(arr, dtype=np.float32)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _new_faiss_index(dimension: int):
    try:
        import faiss
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'faiss-cpu'. Install project requirements first."
        ) from exc
    return faiss.IndexFlatIP(dimension)
