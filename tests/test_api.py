"""HTTP-level tests for the FastAPI app."""

import pytest
from fastapi.testclient import TestClient

import app.main as main

EVAL = {
    "question": "What is photosynthesis?",
    "model_answer": "Photosynthesis converts light energy, water and carbon dioxide into glucose and oxygen.",
    "student_answer": "Plants use sunlight, water and carbon dioxide to make glucose.",
}


@pytest.fixture
def client():
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "healthy"
    assert "llm_providers" in body


def test_evaluate_without_keys_uses_flagged_fallback(client):
    resp = client.post("/evaluate", json=EVAL)
    assert resp.status_code == 200
    body = resp.json()
    assert body["scores"]["evaluation_method"] == "rule-based"
    assert body["warnings"] and body["integrity"]["needs_review"]
    assert body["evaluation_id"]


def test_evaluate_rejects_unknown_provider(client):
    assert client.post("/evaluate", json={**EVAL, "provider": "llama"}).status_code == 422


def test_unrecognised_user_key_is_a_client_error(client):
    resp = client.post("/evaluate", json={**EVAL, "api_key": "mystery"})
    assert resp.status_code == 400
    assert "provider" in resp.json()["detail"]


def test_llm_outage_with_user_key_is_502(client, recording_provider):
    from app.llm.providers import ProviderError

    recording_provider.error = ProviderError("gemini", "service unavailable")
    resp = client.post("/evaluate", json={**EVAL, "api_key": "AIza-user"})
    assert resp.status_code == 502


def test_reference_document_lifecycle(client):
    notes = b"Photosynthesis happens in chloroplasts.\n\nChlorophyll absorbs light energy."
    files = {"file": ("bio.txt", notes, "text/plain")}

    up = client.post("/teacher-documents/upload", params={"collection": "Biology"}, files=files)
    assert up.status_code == 200, up.text
    doc = up.json()
    assert doc["collection"] == "biology" and doc["chunks_added"] >= 1

    dup = client.post("/teacher-documents/upload", params={"collection": "biology"}, files=files)
    assert dup.json()["duplicate"] is True

    names = {c["name"]: c for c in client.get("/rag/collections").json()["collections"]}
    assert names["biology"]["documents"] == 1

    listed = client.get("/api/documents", params={"collection": "biology"}).json()["documents"]
    assert [d["id"] for d in listed] == [doc["document_id"]]

    hits = client.post("/rag/retrieve", json={"query": "chlorophyll light", "collection": "biology"}).json()
    assert hits["count"] >= 1

    gone = client.delete(f"/teacher-documents/{doc['document_id']}")
    assert gone.status_code == 200 and gone.json()["chunks_removed"] >= 1
    assert client.get("/rag/status", params={"collection": "biology"}).json()["total_chunks"] == 0
    assert client.delete(f"/teacher-documents/{doc['document_id']}").status_code == 404


def test_reset_clears_only_one_collection(client):
    for name in ("alpha", "beta"):
        client.post(
            "/teacher-documents/upload",
            params={"collection": name},
            files={"file": (f"{name}.txt", f"Notes for {name} course.".encode(), "text/plain")},
        )
    assert client.delete("/rag/reset", params={"collection": "alpha"}).json()["total_chunks"] == 0
    assert client.get("/rag/status", params={"collection": "beta"}).json()["total_chunks"] == 1
    assert client.get("/api/documents", params={"collection": "alpha"}).json()["count"] == 0


def test_invalid_collection_is_400(client):
    assert client.get("/rag/status", params={"collection": "../../etc"}).status_code == 400
    assert client.post("/evaluate", json={**EVAL, "collection": "../x"}).status_code == 400


def test_dataset_evaluation_is_post_only(client):
    resp = client.post("/dataset/evaluate", json={"max_records": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2
    assert body["results"][0]["ground_truth_score"] is not None
    assert client.get("/dataset/evaluate").status_code == 405


def test_batch_endpoint_validates_records(client):
    assert client.post("/evaluate/batch", json={"records": []}).status_code == 422
    ok = client.post("/evaluate/batch", json={"records": [EVAL]})
    assert ok.status_code == 200 and ok.json()["results"][0]["id"] == 1


def test_internal_errors_do_not_leak_details(client, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("secret database password in traceback")

    monkeypatch.setattr(main, "evaluate_answer", boom)
    resp = client.post("/evaluate", json=EVAL)
    assert resp.status_code == 500
    assert "secret" not in resp.text
