import pytest

pytest.importorskip("faiss")

from app import embedding
from rag.vector_store import (
    InvalidCollectionError,
    VectorStore,
    clear_store_cache,
    get_vector_store,
    list_collections,
    normalize_collection_name,
)

PHOTO = "Photosynthesis converts sunlight water and carbon dioxide into glucose in chloroplasts."
MITO = "Mitochondria release energy from food through cellular respiration."


def test_adds_and_retrieves_ranked_chunks():
    store = VectorStore()
    added = store.add_document(chunks=[PHOTO, MITO], source="notes.txt", document_id="doc-1")
    results = store.search("How does photosynthesis use sunlight and carbon dioxide?", limit=2)

    assert added["chunks_added"] == 2 and store.count == 2
    assert results[0]["document_id"] == "doc-1"
    assert results[0]["source"] == "notes.txt"
    assert "Photosynthesis" in results[0]["text"]
    assert results[0]["score"] > results[1]["score"]


def test_min_score_drops_unrelated_chunks():
    store = VectorStore()
    store.add_document([PHOTO, MITO], source="notes.txt")
    results = store.search("photosynthesis sunlight glucose chloroplasts", limit=5, min_score=0.3)
    assert [r["text"] for r in results] == [PHOTO]


def test_collection_survives_restart(tmp_path):
    first = VectorStore(collection="biology", persist_dir=tmp_path / "biology")
    first.add_document([PHOTO, MITO], source="notes.txt", document_id="doc-1")

    reloaded = VectorStore(collection="biology", persist_dir=tmp_path / "biology")

    assert reloaded.count == 2
    assert reloaded.documents() == [{"document_id": "doc-1", "source": "notes.txt", "chunk_count": 2}]
    assert reloaded.search("photosynthesis sunlight", limit=1)[0]["text"] == PHOTO


def test_collections_are_isolated():
    get_vector_store("biology").add_document([PHOTO], source="bio.txt")
    get_vector_store("physics").add_document(["Ohm's law: V = I R."], source="phys.txt")

    bio_hits = get_vector_store("biology").search("Ohm law voltage current resistance", limit=5)
    assert all(hit["collection"] == "biology" for hit in bio_hits)
    assert "physics" in list_collections() and "biology" in list_collections()

    clear_store_cache()  # reload from disk
    assert get_vector_store("physics").count == 1


def test_delete_document_removes_only_its_chunks(tmp_path):
    store = VectorStore(collection="c", persist_dir=tmp_path / "c")
    store.add_document([PHOTO], source="a.txt", document_id="a")
    store.add_document([MITO], source="b.txt", document_id="b")

    assert store.delete_document("a") == 1
    assert store.delete_document("missing") == 0
    assert store.count == 1
    assert VectorStore(collection="c", persist_dir=tmp_path / "c").documents()[0]["document_id"] == "b"


def test_duplicate_upload_is_not_indexed_twice():
    store = VectorStore()
    first = store.add_document([PHOTO], source="a.txt")
    second = store.add_document([PHOTO], source="copy-of-a.txt")
    assert second["duplicate"] is True
    assert second["document_id"] == first["document_id"]
    assert store.count == 1


def test_reset_removes_files(tmp_path):
    store = VectorStore(collection="c", persist_dir=tmp_path / "c")
    store.add_document([PHOTO], source="a.txt")
    store.reset()
    assert store.count == 0
    assert not (tmp_path / "c").exists()


def test_changing_embedding_model_reembeds(tmp_path, monkeypatch):
    VectorStore(collection="c", persist_dir=tmp_path / "c").add_document([PHOTO], source="a.txt")
    monkeypatch.setattr(embedding, "get_model_name", lambda: "another-model")

    reloaded = VectorStore(collection="c", persist_dir=tmp_path / "c")

    assert reloaded.count == 1
    assert '"embedding_model": "another-model"' in (tmp_path / "c" / "chunks.json").read_text()


@pytest.mark.parametrize("bad", ["../etc", "a/b", "", "x" * 65, "-leading"])
def test_invalid_collection_names_are_rejected(bad):
    with pytest.raises(InvalidCollectionError):
        normalize_collection_name(bad, default="")


def test_collection_names_are_normalised():
    assert normalize_collection_name("Biology 101") == "biology-101"
    assert normalize_collection_name(None, default="default") == "default"


def test_changes_saved_by_another_process_are_picked_up(tmp_path):
    api_side = VectorStore(collection="c", persist_dir=tmp_path / "c")
    worker_side = VectorStore(collection="c", persist_dir=tmp_path / "c")  # e.g. the job worker

    api_side.add_document([PHOTO], source="a.txt", document_id="a")
    worker_side.reload_if_changed()
    assert worker_side.count == 1

    api_side.reset()
    worker_side.reload_if_changed()
    assert worker_side.count == 0
