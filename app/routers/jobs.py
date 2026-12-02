"""
app/routers/jobs.py
-------------------
Start and follow background jobs: batch grading, the sample dataset, and a
whole class of answer sheets (typed sheets as JSON, or scans in a ZIP).
"""

from __future__ import annotations

import re
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app import jobs
from app.auth import Principal, require_teacher
from app.uploads import save_upload, upload_suffix

router = APIRouter(tags=["Jobs"])

ProviderName = Literal["gemini", "openai", "anthropic"]
OCREngine = Literal["auto", "vision", "tesseract"]
SHEET_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".txt", ".md"}
_MAX_COMPRESSION_RATIO = 100


class RecordIn(BaseModel):
    question: str
    model_answer: str
    student_answer: str
    rubric: Optional[str] = None
    collection: Optional[str] = None
    id: Optional[int] = None
    score: Optional[float] = None


class BatchJobRequest(BaseModel):
    records: List[RecordIn] = Field(..., min_length=1, max_length=1000)
    collection: Optional[str] = None
    provider: Optional[ProviderName] = None


class DatasetJobRequest(BaseModel):
    max_records: int = Field(5, ge=1, le=500)
    collection: Optional[str] = None
    provider: Optional[ProviderName] = None


class SheetIn(BaseModel):
    student_name: str = Field(..., min_length=1, max_length=150)
    roll_number: Optional[str] = Field(None, max_length=50)
    text: Optional[str] = None
    answers: Optional[Dict[str, str]] = None


class SheetsJobRequest(BaseModel):
    sheets: List[SheetIn] = Field(..., min_length=1, max_length=500)
    provider: Optional[ProviderName] = None


def _owner(principal: Principal) -> Optional[str]:
    return None if principal.anonymous else principal.id


def _visible_job(job_id: str, principal: Principal):
    job = jobs.get_job(job_id)
    if job is None or not (principal.anonymous or principal.role == "admin" or job.created_by == principal.id):
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.post("/api/jobs/batch", status_code=202)
def start_batch_job(payload: BatchJobRequest, principal: Principal = Depends(require_teacher)):
    """Grade up to 1000 records in the background."""
    records = [r.model_dump() for r in payload.records]
    return jobs.enqueue(
        "batch", {"records": records, "collection": payload.collection, "provider": payload.provider,
                  "user_id": _owner(principal)},
        total=len(records), label=f"Batch of {len(records)} answers", created_by=_owner(principal),
    )


@router.post("/api/jobs/dataset", status_code=202)
def start_dataset_job(payload: DatasetJobRequest, principal: Principal = Depends(require_teacher)):
    """Grade the first records of the bundled sample dataset in the background."""
    return jobs.enqueue(
        "dataset", {**payload.model_dump(), "user_id": _owner(principal)},
        total=payload.max_records, label=f"Sample dataset ({payload.max_records} records)",
        created_by=_owner(principal),
    )


@router.post("/api/exams/{exam_id}/jobs/sheets", status_code=202)
def start_sheets_job(exam_id: str, payload: SheetsJobRequest, principal: Principal = Depends(require_teacher)):
    """Grade a whole class of typed answer sheets for an exam."""
    exam = _exam_or_404(exam_id)
    sheets = [s.model_dump() for s in payload.sheets]
    for sheet in sheets:
        if not (sheet["text"] or "").strip() and not sheet["answers"]:
            raise HTTPException(status_code=400, detail=f"{sheet['student_name']}: the sheet is empty.")
    return jobs.enqueue(
        "exam_sheets", {"exam_id": exam.id, "sheets": sheets, "provider": payload.provider},
        total=len(sheets), label=f"{exam.title}: {len(sheets)} answer sheets", created_by=_owner(principal),
    )


@router.post("/api/exams/{exam_id}/jobs/sheets-zip", status_code=202)
def start_sheets_zip_job(
    exam_id: str,
    file: UploadFile = File(..., description="ZIP of answer sheets named '<roll>_<name>.pdf' or '<name>.jpg'"),
    ocr_engine: Optional[OCREngine] = Form(None),
    provider: Optional[ProviderName] = Form(None),
    principal: Principal = Depends(require_teacher),
):
    """
    Grade a whole class from one ZIP of scanned/photographed sheets (or .txt).
    Each file is one student; the file name gives the student, e.g.
    `R01_Asha_Rao.pdf` → roll number R01, name "Asha Rao".
    """
    exam = _exam_or_404(exam_id)
    if upload_suffix(file) != ".zip":
        raise HTTPException(status_code=400, detail="Upload a .zip file.")

    job_id = str(uuid.uuid4())
    target = jobs.job_upload_dir(job_id)
    archive_path = None
    try:
        archive_path = save_upload(file, ".zip")
        sheets = _extract_sheets(archive_path, target)
    except HTTPException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    except zipfile.BadZipFile as exc:
        shutil.rmtree(target, ignore_errors=True)
        raise HTTPException(status_code=400, detail="The file is not a valid ZIP archive.") from exc
    finally:
        file.file.close()
        if archive_path and archive_path.exists():
            archive_path.unlink()

    return jobs.enqueue(
        "exam_sheets",
        {"exam_id": exam.id, "sheets": sheets, "provider": provider, "ocr_engine": ocr_engine},
        total=len(sheets), label=f"{exam.title}: {len(sheets)} scanned sheets",
        created_by=_owner(principal), job_id=job_id,
    )


@router.get("/api/jobs")
def list_jobs(limit: int = Query(20, ge=1, le=100), principal: Principal = Depends(require_teacher)):
    owner = None if (principal.anonymous or principal.role == "admin") else principal.id
    items = jobs.list_jobs(created_by=owner, limit=limit)
    return {"count": len(items), "jobs": items}


@router.get("/api/jobs/{job_id}")
def get_job(job_id: str, include_result: bool = Query(True), principal: Principal = Depends(require_teacher)):
    return _visible_job(job_id, principal).to_dict(include_result=include_result)


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, principal: Principal = Depends(require_teacher)):
    _visible_job(job_id, principal)
    return jobs.request_cancel(job_id)


# ── Helpers ──────────────────────────────────

def _exam_or_404(exam_id: str):
    from database.exam_repository import ExamRepository

    exam = ExamRepository.get_exam(exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return exam


def student_from_filename(filename: str) -> tuple:
    """'R01_Asha_Rao.pdf' → ('Asha Rao', 'R01'); 'Asha Rao.jpg' → ('Asha Rao', None)."""
    stem = Path(filename).stem.strip()
    parts = [p for p in re.split(r"[_]+", stem) if p]
    if len(parts) > 1 and any(ch.isdigit() for ch in parts[0]):
        roll, name_parts = parts[0], parts[1:]
    else:
        roll, name_parts = None, parts
    name = " ".join(re.sub(r"[-.]+", " ", " ".join(name_parts)).split()) or stem
    return name, roll


def _extract_sheets(archive_path: Path, target: Path) -> list:
    """Unpack answer sheets safely and describe them for the job."""
    from config import get_settings

    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    sheets = []
    with zipfile.ZipFile(archive_path) as archive:
        members = [
            m for m in archive.infolist()
            if not m.is_dir()
            and not m.filename.startswith("__MACOSX/")
            and not Path(m.filename).name.startswith(".")
            and Path(m.filename).suffix.lower() in SHEET_EXTENSIONS
        ]
        if not members:
            raise HTTPException(status_code=400, detail="The ZIP contains no answer sheets (PDF, image or .txt).")
        if len(members) > settings.max_job_files:
            raise HTTPException(status_code=400, detail=f"At most {settings.max_job_files} sheets per ZIP.")
        target.mkdir(parents=True, exist_ok=True)
        for index, member in enumerate(sorted(members, key=lambda m: m.filename)):
            if member.file_size > max_bytes:
                raise HTTPException(status_code=413, detail=f"{member.filename} is larger than {settings.max_upload_mb} MB.")
            if member.compress_size and member.file_size / member.compress_size > _MAX_COMPRESSION_RATIO:
                raise HTTPException(status_code=400, detail=f"{member.filename} looks like a ZIP bomb.")
            # Never use the archive's own path on disk (no "../" escapes).
            destination = target / f"{index:04d}{Path(member.filename).suffix.lower()}"
            with archive.open(member) as source, open(destination, "wb") as out:
                shutil.copyfileobj(source, out, length=1024 * 1024)
            name, roll = student_from_filename(Path(member.filename).name)
            sheets.append({"student_name": name, "roll_number": roll, "file": str(destination),
                           "filename": Path(member.filename).name})
    return sheets
