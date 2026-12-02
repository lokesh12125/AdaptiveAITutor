"""Background job queue, worker, and whole-class grading jobs."""

import io
import threading
import zipfile

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import jobs
from app.routers.jobs import student_from_filename
from app.worker import Worker

QUESTIONS = [
    {"number": 1, "question": "What is photosynthesis?",
     "model_answer": "Photosynthesis converts light energy, water and carbon dioxide into glucose and oxygen.", "max_marks": 5},
    {"number": 2, "question": "What do mitochondria do?",
     "model_answer": "Mitochondria produce ATP through cellular respiration.", "max_marks": 5},
]
RECORD = {
    "question": "What is photosynthesis?",
    "model_answer": "Photosynthesis converts light energy, water and carbon dioxide into glucose and oxygen.",
    "student_answer": "Plants use sunlight, water and carbon dioxide to make glucose.",
}


@pytest.fixture
def client():
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def exam(client):
    return client.post("/api/exams", json={"title": "Bio", "questions": QUESTIONS}).json()


def _run_all():
    worker = Worker("test-worker")
    while worker.run_once():
        pass


def test_batch_job_lifecycle(client, recording_provider):
    job = client.post("/api/jobs/batch", json={"records": [RECORD, RECORD, {**RECORD, "id": 7, "score": 6}]})
    assert job.status_code == 202
    job_id = job.json()["id"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"

    _run_all()

    done = client.get(f"/api/jobs/{job_id}").json()
    assert done["status"] == "completed"
    assert done["progress"] == {"done": 3, "total": 3, "percent": 100.0}
    assert done["result"]["count"] == 3
    assert done["result"]["results"][2]["id"] == 7 and done["result"]["results"][2]["ground_truth_score"] == 6
    assert "pipeline_trace" not in done["result"]["results"][0]
    assert client.get(f"/api/jobs/{job_id}", params={"include_result": False}).json().get("result") is None
    assert client.get("/api/jobs").json()["jobs"][0]["id"] == job_id


def test_dataset_job(client):
    job_id = client.post("/api/jobs/dataset", json={"max_records": 2}).json()["id"]
    _run_all()
    assert jobs.get_job(job_id).result_json["count"] == 2


def test_typed_class_sheets_job(client, exam, recording_provider):
    sheets = [
        {"student_name": "Asha", "roll_number": "R1", "text": "Q1 Plants use light to make glucose.\nQ2 They make ATP."},
        {"student_name": "Ravi", "answers": {"1": "Sunlight makes sugar in plants."}},
        {"student_name": "Bad", "text": "No labels at all here."},
    ]
    job = client.post(f"/api/exams/{exam['id']}/jobs/sheets", json={"sheets": sheets}).json()
    _run_all()

    result = client.get(f"/api/jobs/{job['id']}").json()["result"]
    assert [g["student_name"] for g in result["graded"]] == ["Asha", "Ravi"]
    assert result["failed"][0]["student_name"] == "Bad" and "labels" in result["failed"][0]["error"]
    assert client.get(f"/api/exams/{exam['id']}/submissions").json()["count"] == 2


def test_zip_of_scanned_sheets(client, exam, recording_provider):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("class/R01_Asha_Rao.txt", "Q1 Plants use light energy to make glucose and oxygen.")
        z.writestr("class/Ravi Kumar.txt", "Q2 Mitochondria produce ATP.")
        z.writestr("__MACOSX/._junk.txt", "ignored")
        z.writestr("class/notes.docx", "ignored: unsupported type")
    resp = client.post(f"/api/exams/{exam['id']}/jobs/sheets-zip",
                       files={"file": ("class.zip", archive.getvalue(), "application/zip")})
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]
    assert resp.json()["progress"]["total"] == 2
    upload_dir = jobs.job_upload_dir(job_id)
    assert sorted(p.name for p in upload_dir.iterdir()) == ["0000.txt", "0001.txt"]

    _run_all()

    result = jobs.get_job(job_id).result_json
    assert {(g["student_name"], g["roll_number"]) for g in result["graded"]} == {("Asha Rao", "R01"), ("Ravi Kumar", None)}
    assert not upload_dir.exists()  # uploaded files are removed after the job


def test_zip_validation(client, exam):
    def post(data, name="class.zip"):
        return client.post(f"/api/exams/{exam['id']}/jobs/sheets-zip", files={"file": (name, data, "application/zip")})

    assert post(b"not a zip").status_code == 400
    assert post(b"x", name="sheet.pdf").status_code == 400
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("readme.docx", "nothing usable")
    assert post(empty.getvalue()).status_code == 400

    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.txt", "0" * 5_000_000)
    assert "ZIP bomb" in post(bomb.getvalue()).json()["detail"]


def test_zip_entries_cannot_escape_the_upload_folder(client, exam, recording_provider):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../../evil.txt", "Q1 Plants use light energy to make glucose.")
    job_id = client.post(f"/api/exams/{exam['id']}/jobs/sheets-zip",
                         files={"file": ("c.zip", archive.getvalue(), "application/zip")}).json()["id"]
    files = list(jobs.job_upload_dir(job_id).iterdir())
    assert [f.name for f in files] == ["0000.txt"]


def test_cancel_queued_and_running_jobs(client, recording_provider, monkeypatch):
    queued = client.post("/api/jobs/batch", json={"records": [RECORD]}).json()["id"]
    assert client.post(f"/api/jobs/{queued}/cancel").json()["status"] == "cancelled"

    running = client.post("/api/jobs/batch", json={"records": [RECORD] * 5}).json()["id"]
    original = jobs.report_progress

    def cancel_after_first(job_id, done, total=None):
        if done == 1:
            jobs.request_cancel(job_id)
        return original(job_id, done, total)

    monkeypatch.setattr(jobs, "report_progress", cancel_after_first)
    _run_all()
    job = jobs.get_job(running)
    assert job.status == "cancelled" and job.progress_done == 1


def test_failing_job_is_recorded_and_worker_survives(client, monkeypatch):
    def boom(params, progress):
        raise RuntimeError("provider exploded")

    monkeypatch.setitem(jobs.HANDLERS, "batch", boom)
    job_id = client.post("/api/jobs/batch", json={"records": [RECORD]}).json()["id"]
    ok_id = client.post("/api/jobs/dataset", json={"max_records": 1}).json()["id"]
    _run_all()
    assert jobs.get_job(job_id).status == "failed" and "exploded" in jobs.get_job(job_id).error
    assert jobs.get_job(ok_id).status == "completed"


def test_jobs_are_claimed_once_by_concurrent_workers(client, monkeypatch):
    ran = []
    lock = threading.Lock()

    def record(params, progress):
        with lock:
            ran.append(params["n"])
        return {}

    monkeypatch.setitem(jobs.HANDLERS, "batch", record)
    for n in range(6):
        jobs.enqueue("batch", {"n": n}, total=1, label="t")
    threads = [threading.Thread(target=_run_all) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(ran) == list(range(6))


def test_stale_running_jobs_are_failed(client):
    from datetime import datetime, timedelta, timezone

    from database.models import Job
    from database.session import get_session

    job_id = jobs.enqueue("batch", {"records": []}, total=0, label="t")["id"]
    jobs.claim_next("dead-worker")
    with get_session() as session:
        session.query(Job).filter(Job.id == job_id).update({"heartbeat_at": datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)})
    assert jobs.fail_stale_jobs(600) == 1
    assert "stopped" in jobs.get_job(job_id).error


def test_job_visibility_follows_owner(monkeypatch):
    from app.auth import hash_password
    from config import reset_settings
    from database.repository import Repository

    monkeypatch.setenv("AUTH_ENABLED", "true")
    reset_settings()
    for name, role in [("t1", "teacher"), ("t2", "teacher"), ("boss", "admin"), ("kid", "student")]:
        Repository.create_user(name, hash_password("long-enough-pass"), name, role)
    with TestClient(main.app) as c:
        def headers(name):
            token = c.post("/api/auth/login", json={"username": name, "password": "long-enough-pass"}).json()["access_token"]
            return {"Authorization": f"Bearer {token}"}

        job_id = c.post("/api/jobs/dataset", json={"max_records": 1}, headers=headers("t1")).json()["id"]
        assert c.get(f"/api/jobs/{job_id}", headers=headers("t1")).status_code == 200
        assert c.get(f"/api/jobs/{job_id}", headers=headers("t2")).status_code == 404
        assert c.get(f"/api/jobs/{job_id}", headers=headers("boss")).status_code == 200
        assert c.post("/api/jobs/dataset", json={"max_records": 1}, headers=headers("kid")).status_code == 403


@pytest.mark.parametrize("name, expected", [
    ("R01_Asha_Rao.pdf", ("Asha Rao", "R01")),
    ("Asha Rao.jpg", ("Asha Rao", None)),
    ("2024-07_Ravi-Kumar.png", ("Ravi Kumar", "2024-07")),
])
def test_student_from_filename(name, expected):
    assert student_from_filename(name) == expected
