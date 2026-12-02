"""
app/routers/exams.py
--------------------
REST endpoints for exams, answer-sheet grading, gradebooks, report cards,
class analytics, the copy check, and rubric drafting.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import exams
from app.uploads import save_upload, upload_suffix

logger = logging.getLogger("ExplainGrade.exams")

from app.auth import require_teacher  # noqa: E402

# Everything here manages classes and their results: teachers and admins only.
router = APIRouter(tags=["Exams"], dependencies=[Depends(require_teacher)])

ProviderName = Literal["gemini", "openai", "anthropic"]
OCREngine = Literal["auto", "vision", "tesseract"]


class QuestionIn(BaseModel):
    number: int = Field(..., ge=1, le=999)
    question: str = Field(..., min_length=3)
    model_answer: str = Field(..., min_length=3)
    rubric: Optional[str] = None
    max_marks: float = Field(10.0, gt=0, le=1000)


class ExamCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    subject: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    collection: Optional[str] = Field(None, description="Reference-document collection for grading")
    questions: List[QuestionIn] = Field(..., min_length=1, max_length=100)


class QuestionUpdate(BaseModel):
    question: Optional[str] = Field(None, min_length=3)
    model_answer: Optional[str] = Field(None, min_length=3)
    rubric: Optional[str] = None
    max_marks: Optional[float] = Field(None, gt=0, le=1000)


class SubmissionIn(BaseModel):
    student_name: str = Field(..., min_length=1, max_length=150)
    roll_number: Optional[str] = Field(None, max_length=50)
    text: Optional[str] = Field(None, description="Whole answer sheet with Q1/Q2 … labels")
    answers: Optional[Dict[str, str]] = Field(None, description='Answers by question number, e.g. {"1": "…"}')
    provider: Optional[ProviderName] = None
    api_key: Optional[str] = None


class RubricRequest(BaseModel):
    question: str = Field(..., min_length=3)
    model_answer: str = Field(..., min_length=3)
    max_marks: float = Field(10.0, gt=0, le=1000)


def _call(fn, *args, **kwargs):
    """Run a service call, mapping its errors to HTTP status codes."""
    try:
        return fn(*args, **kwargs)
    except exams.ExamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ── Exams ────────────────────────────────────

@router.post("/api/exams")
def create_exam(payload: ExamCreate):
    """Create an exam with numbered questions, each with its own answer key."""
    return _call(
        exams.create_exam,
        payload.title,
        [q.model_dump() for q in payload.questions],
        subject=payload.subject,
        description=payload.description,
        collection=payload.collection,
    )


@router.get("/api/exams")
def list_exams():
    from database.exam_repository import ExamRepository

    items = ExamRepository.list_exams()
    return {"count": len(items), "exams": items}


@router.get("/api/exams/{exam_id}")
def get_exam(exam_id: str):
    return _call(exams.get_exam_or_error, exam_id).to_dict()


@router.patch("/api/exams/{exam_id}/questions/{number}")
def update_question(exam_id: str, number: int, payload: QuestionUpdate):
    """Edit a question (e.g. save a generated rubric). Affects answers graded afterwards."""
    from database.exam_repository import ExamRepository

    question = ExamRepository.update_question(exam_id, number, **payload.model_dump())
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return question.to_dict()


@router.delete("/api/exams/{exam_id}")
def delete_exam(exam_id: str):
    """Delete an exam with its questions, submissions and their evaluations."""
    from database.exam_repository import ExamRepository

    if not ExamRepository.delete_exam(exam_id):
        raise HTTPException(status_code=404, detail="Exam not found.")
    return {"deleted": exam_id}


# ── Submissions ──────────────────────────────

@router.post("/api/exams/{exam_id}/submissions")
def submit_text(exam_id: str, payload: SubmissionIn):
    """Grade a typed answer sheet: one text with Q1/Q2 labels, or answers by number."""
    if not (payload.text and payload.text.strip()) and not payload.answers:
        raise HTTPException(status_code=400, detail="Provide the answer sheet text or answers by question.")
    return _call(
        exams.grade_submission,
        exam_id,
        payload.student_name,
        payload.roll_number,
        text=payload.text or "",
        answers=payload.answers,
        source="text",
        api_key=payload.api_key,
        provider=payload.provider,
    )


@router.post("/api/exams/{exam_id}/submissions/file")
def submit_file(
    exam_id: str,
    file: UploadFile = File(...),
    student_name: str = Form(...),
    roll_number: Optional[str] = Form(None),
    ocr_engine: Optional[OCREngine] = Form(None),
    provider: Optional[ProviderName] = Form(None),
):
    """
    Grade a scanned or photographed answer sheet (PDF/image) or a .txt file.
    Handwriting is transcribed by a vision LLM when one is configured.
    """
    from ocr import OCRPipelineError, UnsupportedFileTypeError, extract_answer_pages

    _call(exams.get_exam_or_error, exam_id)  # 404 before doing any OCR work
    suffix = upload_suffix(file)
    temp_path = None
    try:
        temp_path = save_upload(file, suffix)
        extraction = extract_answer_pages(temp_path, engine=ocr_engine)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRPipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        file.file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()

    if not extraction.text:
        raise HTTPException(status_code=400, detail="No text could be read from the file.")
    detail = _call(
        exams.grade_submission,
        exam_id,
        student_name,
        roll_number,
        text=extraction.text,
        pages=extraction.pages,
        source="file",
        filename=file.filename,
        ocr=extraction.info(),
        provider=provider,
    )
    detail["extracted_text"] = extraction.text
    return detail


@router.get("/api/exams/{exam_id}/submissions")
def list_submissions(exam_id: str):
    items = _call(exams.list_submission_summaries, exam_id)
    return {"count": len(items), "submissions": items}


@router.get("/api/submissions/{submission_id}")
def get_submission(submission_id: str):
    return _call(exams.submission_detail, submission_id)


@router.delete("/api/submissions/{submission_id}")
def delete_submission(submission_id: str):
    from database.exam_repository import ExamRepository

    if not ExamRepository.delete_submission(submission_id):
        raise HTTPException(status_code=404, detail="Submission not found.")
    return {"deleted": submission_id}


# ── Exports ──────────────────────────────────

@router.get("/api/submissions/{submission_id}/report.pdf")
def submission_report_card(submission_id: str):
    from app.report_generator import generate_report_card_pdf, report_card_filename

    detail = _call(exams.submission_detail, submission_id)
    return Response(
        generate_report_card_pdf(detail),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_card_filename(detail)}"'},
    )


@router.get("/api/exams/{exam_id}/report-cards.zip")
def exam_report_cards(exam_id: str):
    from app.report_generator import report_cards_zip

    details = _call(exams.list_submission_summaries, exam_id)
    if not details:
        raise HTTPException(status_code=404, detail="No submissions for this exam yet.")
    return Response(
        report_cards_zip(details),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="report-cards.zip"'},
    )


@router.get("/api/exams/{exam_id}/gradebook.csv")
def exam_gradebook(exam_id: str):
    csv_text = _call(exams.gradebook_csv, exam_id)
    return Response(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="gradebook.csv"'},
    )


# ── Class insights ───────────────────────────

@router.get("/api/exams/{exam_id}/analytics")
def exam_analytics(exam_id: str):
    """Per-question and per-criterion mastery for every student, weakest areas."""
    return _call(exams.class_analytics, exam_id)


@router.get("/api/exams/{exam_id}/copy-check")
def exam_copy_check(exam_id: str):
    """Pairs of students whose answers share unusually many phrases."""
    return _call(exams.copy_check, exam_id)


# ── Rubrics ──────────────────────────────────

@router.post("/api/rubrics/generate", tags=["Rubrics"])
def generate_rubric(payload: RubricRequest):
    """Draft a marking rubric from a question and model answer (marks sum to max_marks)."""
    from app.rubric_generator import generate_rubric as draft

    try:
        return draft(payload.question, payload.model_answer, payload.max_marks)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
