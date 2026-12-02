"""
app/jobs.py
-----------
Database-backed job queue for long grading runs.

Grading a whole class (or a big batch) can take many minutes, far longer than
an HTTP request should stay open. The API stores a job and returns at once;
a worker (app/worker.py) claims queued jobs, runs them, and records progress,
so the UI can show a progress bar and fetch results when they are ready.

The queue lives in the regular database, so it needs no extra service (no
Redis/Celery) and works with SQLite and PostgreSQL. Claiming is an atomic
"UPDATE … WHERE status='queued'", so several workers never run the same job.

API keys are never stored in job parameters; jobs use the server's
configured providers.
"""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy import update

logger = logging.getLogger("ExplainGrade.jobs")

ACTIVE = ("queued", "running")


class JobCancelled(Exception):
    """Raised inside a handler when the job was cancelled."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ─────────────────────────────────────────────
# Queue operations
# ─────────────────────────────────────────────

def enqueue(kind: str, params: dict, total: int, label: str, created_by: Optional[str] = None,
            job_id: Optional[str] = None) -> dict:
    from database.models import Job
    from database.session import get_session

    if kind not in HANDLERS:
        raise ValueError(f"Unknown job kind '{kind}'.")
    with get_session() as session:
        job = Job(kind=kind, params_json=params, progress_total=total, label=label, created_by=created_by)
        if job_id:
            job.id = job_id
        session.add(job)
        session.flush()
        return job.to_dict(include_result=False)


def get_job(job_id: str):
    from database.models import Job
    from database.session import get_session

    with get_session() as session:
        job = session.query(Job).filter(Job.id == job_id).first()
        if job:
            session.expunge(job)
        return job


def list_jobs(created_by: Optional[str] = None, limit: int = 20) -> list:
    from database.models import Job
    from database.session import get_session

    with get_session() as session:
        query = session.query(Job)
        if created_by is not None:
            query = query.filter(Job.created_by == created_by)
        jobs = query.order_by(Job.created_at.desc()).limit(limit).all()
        return [j.to_dict(include_result=False) for j in jobs]


def claim_next(worker_id: str):
    """Atomically take the oldest queued job. Returns it, or None."""
    from database.models import Job
    from database.session import get_session

    for _ in range(5):
        with get_session() as session:
            candidate = (
                session.query(Job.id).filter(Job.status == "queued").order_by(Job.created_at).first()
            )
            if candidate is None:
                return None
            claimed = session.execute(
                update(Job)
                .where(Job.id == candidate.id, Job.status == "queued")
                .values(status="running", worker_id=worker_id, started_at=_now(), heartbeat_at=_now())
            ).rowcount
        if claimed == 1:
            return get_job(candidate.id)
    return None  # lost every race; try again next poll


def report_progress(job_id: str, done: int, total: Optional[int] = None) -> bool:
    """Record progress and heartbeat. Returns True if cancellation was requested."""
    from database.models import Job
    from database.session import get_session

    with get_session() as session:
        job = session.query(Job).filter(Job.id == job_id).first()
        if job is None:
            return True
        job.progress_done = done
        if total is not None:
            job.progress_total = total
        job.heartbeat_at = _now()
        return bool(job.cancel_requested)


def finish(job_id: str, status: str, result=None, error: Optional[str] = None) -> None:
    from database.models import Job
    from database.session import get_session

    with get_session() as session:
        job = session.query(Job).filter(Job.id == job_id).first()
        if job is None:
            return
        job.status = status
        job.result_json = result
        job.error = error
        job.finished_at = _now()


def request_cancel(job_id: str) -> Optional[dict]:
    """Cancel a queued job now, or ask a running job to stop after its current item."""
    from database.models import Job
    from database.session import get_session

    with get_session() as session:
        job = session.query(Job).filter(Job.id == job_id).first()
        if job is None:
            return None
        if job.status == "queued":
            job.status, job.finished_at = "cancelled", _now()
        elif job.status == "running":
            job.cancel_requested = True
        session.flush()
        return job.to_dict(include_result=False)


def fail_stale_jobs(stale_after_seconds: int) -> int:
    """Mark running jobs whose worker stopped sending heartbeats as failed."""
    from database.models import Job
    from database.session import get_session

    cutoff = _now() - timedelta(seconds=stale_after_seconds)
    with get_session() as session:
        stale = (
            session.query(Job)
            .filter(Job.status == "running")
            .filter((Job.heartbeat_at.is_(None)) | (Job.heartbeat_at < cutoff))
            .all()
        )
        for job in stale:
            job.status, job.finished_at = "failed", _now()
            job.error = "The worker stopped while running this job (server restart?). Start it again."
        return len(stale)


# ─────────────────────────────────────────────
# Running a job
# ─────────────────────────────────────────────

def run_job(job) -> None:
    """Execute a claimed job and record its outcome."""
    handler = HANDLERS[job.kind]
    params = job.params_json or {}

    def progress(done: int, total: Optional[int] = None) -> None:
        if report_progress(job.id, done, total):
            raise JobCancelled()

    try:
        result = handler(params, progress)
    except JobCancelled:
        logger.info("Job %s cancelled", job.id)
        finish(job.id, "cancelled", error="Cancelled by user.")
    except Exception as exc:  # a job must never take the worker down
        logger.exception("Job %s failed", job.id)
        finish(job.id, "failed", error=str(exc) or exc.__class__.__name__)
    else:
        finish(job.id, "completed", result=result)
    finally:
        upload_dir = job_upload_dir(job.id)
        if upload_dir.exists():
            shutil.rmtree(upload_dir, ignore_errors=True)


def job_upload_dir(job_id: str) -> Path:
    from config import get_settings

    return Path(get_settings().upload_dir) / "jobs" / job_id


# ─────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────

def _batch(params: dict, progress: Callable) -> dict:
    """Evaluate records one by one (same output as POST /evaluate/batch)."""
    from app.evaluator import evaluate_answer

    records = params.get("records") or []
    results = []
    progress(0, len(records))
    for i, record in enumerate(records):
        result = evaluate_answer(
            question=record.get("question", ""),
            model_answer=record.get("model_answer", ""),
            student_answer=record.get("student_answer", ""),
            rubric=record.get("rubric"),
            collection=record.get("collection") or params.get("collection"),
            provider=params.get("provider"),
            user_id=params.get("user_id"),
        )
        result["id"] = record.get("id") or i + 1
        result["ground_truth_score"] = record.get("score")
        result.pop("pipeline_trace", None)  # keep stored results compact
        results.append(result)
        progress(i + 1)
    return {"count": len(results), "results": results}


def _dataset(params: dict, progress: Callable) -> dict:
    import json

    from config import get_settings

    records = json.loads(Path(get_settings().dataset_path).read_text(encoding="utf-8"))
    return _batch({**params, "records": records[: int(params.get("max_records", 5))]}, progress)


def _exam_sheets(params: dict, progress: Callable) -> dict:
    """Grade many students' answer sheets for one exam."""
    from app import exams
    from ocr import extract_answer_pages

    sheets = params.get("sheets") or []
    graded, failed = [], []
    progress(0, len(sheets))
    for i, sheet in enumerate(sheets):
        name = sheet.get("student_name") or f"Student {i + 1}"
        try:
            kwargs = {"text": sheet.get("text") or "", "answers": sheet.get("answers") or None, "source": "text"}
            if sheet.get("file"):
                extraction = extract_answer_pages(sheet["file"], engine=params.get("ocr_engine"))
                if not extraction.text:
                    raise exams.ExamError("No text could be read from the file.")
                kwargs = {"text": extraction.text, "pages": extraction.pages, "source": "file",
                          "filename": sheet.get("filename"), "ocr": extraction.info()}
            detail = exams.grade_submission(
                params["exam_id"], name, sheet.get("roll_number"), provider=params.get("provider"), **kwargs
            )
            graded.append({
                "student_name": name, "roll_number": sheet.get("roll_number"),
                "submission_id": detail["id"], "total_marks": detail["total_marks"],
                "max_total": detail["max_total"], "percentage": detail["percentage"],
                "grade": detail["grade"], "needs_review": detail["needs_review_count"],
                "unanswered": detail["unanswered_count"],
            })
        except Exception as exc:  # one bad sheet must not stop the class
            logger.warning("Sheet %s failed: %s", name, exc)
            failed.append({"student_name": name, "roll_number": sheet.get("roll_number"),
                           "filename": sheet.get("filename"), "error": str(exc)})
        progress(i + 1)
    return {"exam_id": params["exam_id"], "graded": graded, "failed": failed}


HANDLERS = {
    "batch": _batch,
    "dataset": _dataset,
    "exam_sheets": _exam_sheets,
}
