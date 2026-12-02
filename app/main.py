"""
app/main.py
-----------
FastAPI backend for ExplainGrade-AI.
REST endpoints for answer evaluation, OCR, reference-document collections,
analytics and history. All tunables come from config.Settings (.env).
"""

from __future__ import annotations

import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import Principal, require_student, require_teacher
from app.evaluator import evaluate_answer, evaluate_batch
from config import get_settings
from ocr import (
    OCRPipelineError,
    UnsupportedFileTypeError,
    split_pages_into_questions,
)
from rag import (
    InvalidCollectionError,
    Retriever,
    UnsupportedDocumentTypeError,
    chunk_text,
    get_vector_store,
    list_collections,
    load_document_text,
    normalize_collection_name,
)

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("ExplainGrade")

ProviderName = Literal["gemini", "openai", "anthropic"]

# Route guards (see app/auth.py). Students may practise and see their own
# results; everything that manages classes, documents or data needs a teacher.
STUDENT = Depends(require_student)
TEACHER = Depends(require_teacher)


# ─────────────────────────────────────────────
# Lifespan
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("ExplainGrade-AI v%s starting up", settings.app_version)
    try:
        from app.auth import ensure_initial_users
        from database.session import init_db

        init_db()
        ensure_initial_users()
    except Exception as exc:
        logger.error("Database initialization failed: %s", exc)
    if not settings.auth_enabled:
        logger.warning("AUTH_ENABLED=false: every API caller is treated as an administrator.")
    if get_settings().embedded_worker:
        from app.worker import start_embedded_worker

        start_embedded_worker()

    configured = [p for p in settings.provider_order if settings.api_key_for(p)]
    if configured:
        logger.info("LLM providers configured (in order): %s", ", ".join(configured))
    else:
        logger.warning(
            "No LLM API key configured. %s",
            "Answers will get an offline keyword estimate (ALLOW_RULE_BASED_FALLBACK=true)."
            if settings.allow_rule_based_fallback else
            "Evaluation requests will return 503 until GEMINI_API_KEY, OPENAI_API_KEY or ANTHROPIC_API_KEY is set.",
        )
    yield
    from app.worker import stop_embedded_worker

    stop_embedded_worker()


app = FastAPI(
    title=settings.app_name,
    description=(
        "AI answer evaluation for placement preparation: a 7-criterion rubric with "
        "verdicts and caps, multi-sample LLM grading with verified evidence, answer "
        "screening, question bank, assignments, practice, teacher review, exams with "
        "OCR, and analytics."
    ),
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

from app.routers.admin import router as admin_router  # noqa: E402
from app.routers.assessments import router as assessments_router  # noqa: E402
from app.routers.auth import router as auth_router  # noqa: E402
from app.routers.exams import router as exams_router  # noqa: E402
from app.routers.jobs import router as jobs_router  # noqa: E402

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(assessments_router)
app.include_router(exams_router)
app.include_router(jobs_router)

_origins = settings.cors_origin_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    # Browsers reject credentials with a wildcard origin; only allow them for
    # an explicit origin list.
    allow_credentials="*" not in _origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────
# Middleware & error handling
# ─────────────────────────────────────────────

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    duration = round((time.perf_counter() - start_time) * 1000, 1)
    if not request.url.path.startswith(("/docs", "/openapi", "/redoc")):
        logger.info("%s %s → %s (%sms)", request.method, request.url.path, response.status_code, duration)
    response.headers["X-Processing-Time-Ms"] = str(duration)
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    content = {"error": "Internal server error", "path": str(request.url.path)}
    if settings.debug:
        content["detail"] = str(exc)
    return JSONResponse(status_code=500, content=content)


_ERROR_STATUS = {"validation": 400, "llm_not_configured": 503, "llm_unavailable": 502, "pipeline": 500}


def _raise_for_evaluation_error(result: dict) -> None:
    if "error" in result:
        status = _ERROR_STATUS.get(result.get("error_type", "validation"), 400)
        raise HTTPException(status_code=status, detail=result["error"])


# ─────────────────────────────────────────────
# Request models
# ─────────────────────────────────────────────

class EvaluateRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=4000,
                          json_schema_extra={"example": "What is a deadlock? Explain the four necessary conditions."})
    student_answer: str = Field(..., max_length=20000,
                                json_schema_extra={"example": "Two processes each hold a lock the other needs..."})
    model_answer: Optional[str] = Field(None, max_length=20000,
                                        description="Reference answer (optional: without it the AI writes one)")
    key_points: Optional[List[str]] = Field(None, max_length=20, description="Points a full answer must contain")
    topic: Optional[str] = Field(None, max_length=100, json_schema_extra={"example": "Operating Systems"})
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    max_marks: float = Field(10.0, gt=0, le=1000)
    weights: Optional[Dict[str, float]] = Field(None, description="Rubric weights by criterion key")
    rubric: Optional[str] = Field(None, max_length=8000, description="Optional teacher notes / marking guidance")
    collection: Optional[str] = Field(None, description="Reference-document collection to use (default collection if omitted)")
    provider: Optional[ProviderName] = Field(None, description="Force one LLM provider")
    api_key: Optional[str] = Field(None, description="Optional LLM API key; used only with its own provider")


class BatchRecord(BaseModel):
    question: str
    model_answer: str
    student_answer: str
    rubric: Optional[str] = None
    collection: Optional[str] = None
    id: Optional[int] = None
    score: Optional[float] = Field(None, description="Ground-truth score, if known")


class BatchEvaluateRequest(BaseModel):
    records: List[BatchRecord] = Field(..., min_length=1, max_length=200)
    collection: Optional[str] = None
    provider: Optional[ProviderName] = None
    api_key: Optional[str] = None


class DatasetEvaluateRequest(BaseModel):
    max_records: int = Field(5, ge=1, le=50)
    collection: Optional[str] = None
    provider: Optional[ProviderName] = None
    api_key: Optional[str] = None


class ReviewRequest(BaseModel):
    action: Literal["approve", "override"] = Field(..., description="approve = accept the AI score")
    teacher_score: Optional[float] = Field(None, ge=0, le=10, description="New score out of 10 (override)")
    teacher_marks: Optional[float] = Field(None, ge=0, description="Or: new marks out of the question's maximum")
    feedback: Optional[str] = Field(None, max_length=4000)
    reviewer: Optional[str] = Field(None, max_length=100)


class CalibrationFitRequest(BaseModel):
    source: Literal["reviews"] = Field("reviews", description="Fit from teacher-reviewed evaluations")
    save: bool = Field(True, description="Save calibrations that beat the default formula")


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, json_schema_extra={"example": "Explain photosynthesis in plants"})
    top_k: int = Field(5, ge=1, le=20)
    collection: Optional[str] = None


# ─────────────────────────────────────────────
# Health
# ─────────────────────────────────────────────

@app.get("/", tags=["Health"])
def root():
    return {
        "status": "ok",
        "message": f"{settings.app_name} API is running.",
        "version": settings.app_version,
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health():
    providers = [p for p in settings.provider_order if settings.api_key_for(p)]
    current = get_settings()
    return {
        "status": "healthy",
        "version": settings.app_version,
        "auth_enabled": current.auth_enabled,
        "llm_providers": providers,
        "rule_based_fallback": settings.allow_rule_based_fallback,
    }


# ─────────────────────────────────────────────
# Evaluation
# ─────────────────────────────────────────────

@app.post("/evaluate", tags=["Evaluation"])
def evaluate(request: EvaluateRequest, principal: Principal = Depends(require_student)):
    """Evaluate one answer on the 7-criterion rubric (alias of /evaluate/text)."""
    return _evaluate_text_payload(request, principal)


@app.get("/api/rubric", tags=["Evaluation"])
def rubric_definition():
    """The scoring rubric: criteria, default weights, verdicts and caps."""
    from app.rubric import CRITERIA, DIFFICULTIES, VERDICT_CAPS, VERDICTS

    return {
        "criteria": [{"key": c.key, "label": c.label, "default_weight": c.default_weight,
                      "description": c.description} for c in CRITERIA],
        "verdicts": [{"key": k, "label": v, "cap": VERDICT_CAPS.get(k)} for k, v in VERDICTS.items()],
        "difficulties": list(DIFFICULTIES),
        "formula": "total = Σ (weight × criterion score) ÷ Σ weights; marks = total ÷ 10 × max marks",
    }


@app.post("/evaluate/text", tags=["Evaluation"])
def evaluate_text(request: EvaluateRequest, principal: Principal = Depends(require_student)):
    """
    Evaluate a plain-text student answer against a model answer, optional
    rubric, and the reference documents in the chosen collection.
    """
    return _evaluate_text_payload(request, principal)


@app.post("/evaluate/file", tags=["Evaluation"], dependencies=[TEACHER])
def evaluate_file(
    file: UploadFile = File(...),
    question: str = Form(...),
    model_answer: str = Form(...),
    rubric: Optional[str] = Form(None),
    collection: Optional[str] = Form(None),
    provider: Optional[ProviderName] = Form(None),
    api_key: Optional[str] = Form(None),
    split_questions: bool = Form(True),
    ocr_engine: Optional[Literal["auto", "vision", "tesseract"]] = Form(None),
):
    """
    OCR an uploaded answer file and evaluate it. When Q1/Q2-style markers are
    found and split_questions is true, each detected answer is evaluated
    separately (all against the same question/model answer for now).
    """
    pages, ocr_info = _extract_uploaded_pages(file, ocr_engine)
    page_payload = [{"page_number": p.page_number, "text": p.text} for p in pages]
    full_text = "\n\n".join(p["text"] for p in page_payload if p["text"]).strip()
    questions = split_pages_into_questions(pages) if split_questions else []

    common = dict(
        question=question, model_answer=model_answer, rubric=rubric,
        api_key=api_key, collection=collection, provider=provider,
    )

    if questions:
        evaluations = []
        for question_answer in questions:
            result = evaluate_answer(student_answer=question_answer.answer, **common)
            _raise_for_evaluation_error(result)
            evaluations.append({**question_answer.to_dict(), "evaluation": result})
        return {
            "filename": file.filename,
            "ocr": ocr_info,
            "mode": "question_split",
            "page_count": len(page_payload),
            "text": full_text,
            "pages": page_payload,
            "evaluations": evaluations,
        }

    result = evaluate_answer(student_answer=full_text, **common)
    _raise_for_evaluation_error(result)
    return {
        "filename": file.filename,
        "ocr": ocr_info,
        "mode": "full_text",
        "page_count": len(page_payload),
        "text": full_text,
        "pages": page_payload,
        "evaluation": result,
    }


@app.post("/evaluate/batch", tags=["Evaluation"], dependencies=[TEACHER])
def batch_evaluate(request: BatchEvaluateRequest):
    """Evaluate multiple records. Failed records carry an `error` field."""
    _validate_collection_or_400(request.collection)
    records = [r.model_dump() for r in request.records]
    results = evaluate_batch(
        records, api_key=request.api_key, collection=request.collection, provider=request.provider
    )
    return {"count": len(results), "results": results}


# ─────────────────────────────────────────────
# OCR
# ─────────────────────────────────────────────

@app.post("/ocr/extract", tags=["OCR"], dependencies=[TEACHER])
def extract_ocr_text(
    file: UploadFile = File(...),
    ocr_engine: Optional[Literal["auto", "vision", "tesseract"]] = Form(None),
):
    """Extract text from a PDF or image (vision LLM or Tesseract) and split it into Q1/Q2 answers."""
    pages, ocr_info = _extract_uploaded_pages(file, ocr_engine)
    page_payload = [{"page_number": p.page_number, "text": p.text} for p in pages]
    questions = split_pages_into_questions(pages)
    return {
        "filename": file.filename,
        "ocr": ocr_info,
        "page_count": len(page_payload),
        "text": "\n\n".join(p["text"] for p in page_payload if p["text"]).strip(),
        "pages": page_payload,
        "questions": [q.to_dict() for q in questions],
    }


# ─────────────────────────────────────────────
# Reference documents (RAG collections)
# ─────────────────────────────────────────────

@app.post("/teacher-documents/upload", tags=["RAG"], dependencies=[TEACHER])
def upload_teacher_document(
    file: UploadFile = File(...),
    collection: Optional[str] = Query(None, description="Collection (e.g. a course) to index into"),
    chunk_size: Optional[int] = Query(None, ge=200, le=3000),
    overlap: Optional[int] = Query(None, ge=0, le=500),
):
    """Index a teacher/reference document into a collection. Saved to disk."""
    store = _store_or_400(collection)
    chunk_size = chunk_size or settings.default_chunk_size
    overlap = settings.default_overlap if overlap is None else overlap

    suffix = Path(file.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="Uploaded file must have an extension.")

    temp_path = None
    try:
        temp_path = _save_upload(file, suffix)
        text = load_document_text(temp_path)
        if not text.strip():
            raise HTTPException(status_code=400, detail="No text could be extracted from the document.")
        chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
        result = store.add_document(chunks=chunks, source=file.filename or temp_path.name)
    except (UnsupportedDocumentTypeError, UnsupportedFileTypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRPipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        file.file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()

    if not result.get("duplicate"):
        try:
            from database.repository import Repository

            Repository.save_document({
                "document_id": result["document_id"],
                "filename": file.filename,
                "collection": store.collection,
                "source": result.get("source"),
                "file_type": suffix,
                "file_size_bytes": file.size,
                "chunks_added": result.get("chunks_added", 0),
                "characters_extracted": len(text),
                "chunk_size": chunk_size,
                "overlap": overlap,
            })
        except Exception as exc:
            logger.warning("Could not persist document record: %s", exc)

    return {**result, "characters_extracted": len(text)}


@app.delete("/teacher-documents/{document_id}", tags=["RAG"], dependencies=[TEACHER])
def delete_teacher_document(document_id: str, collection: Optional[str] = Query(None)):
    """Remove a document's chunks from its collection and its database record."""
    if collection is None:
        try:
            from database.repository import Repository

            record = Repository.get_document(document_id)
            collection = record.collection if record else None
        except Exception:
            collection = None
    store = _store_or_400(collection)
    removed = store.delete_document(document_id)

    record_deleted = False
    try:
        from database.repository import Repository

        record_deleted = Repository.delete_document(document_id)
    except Exception as exc:
        logger.warning("Could not delete document record: %s", exc)

    if removed == 0 and not record_deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"document_id": document_id, "collection": store.collection, "chunks_removed": removed}


@app.post("/rag/retrieve", tags=["RAG"], dependencies=[TEACHER])
def retrieve_teacher_context(request: RetrieveRequest):
    """Preview which reference chunks a query retrieves from a collection."""
    store = _store_or_400(request.collection)
    results = Retriever(vector_store=store).retrieve(query=request.query, limit=request.top_k)
    return {"collection": store.collection, "count": len(results), "results": results}


@app.get("/rag/collections", tags=["RAG"], dependencies=[STUDENT])
def rag_collections():
    """List collections with their document and chunk counts."""
    names = set(list_collections()) | {settings.default_collection}
    collections = []
    for name in sorted(names):
        store = get_vector_store(name)
        collections.append({
            "name": name,
            "documents": len(store.documents()),
            "total_chunks": store.count,
        })
    return {"default": settings.default_collection, "collections": collections}


@app.get("/rag/status", tags=["RAG"], dependencies=[TEACHER])
def rag_status(collection: Optional[str] = Query(None)):
    store = _store_or_400(collection)
    return {
        "collection": store.collection,
        "total_chunks": store.count,
        "documents": store.documents(),
        "embedding_dimension": store.dimension,
    }


@app.delete("/rag/reset", tags=["RAG"], dependencies=[TEACHER])
def reset_rag_index(collection: Optional[str] = Query(None)):
    """Delete every document in one collection (index files and records)."""
    store = _store_or_400(collection)
    store.reset()

    try:
        from database.repository import Repository

        Repository.delete_documents_in_collection(
            store.collection,
            include_unassigned=store.collection == settings.default_collection,
        )
        Repository.log_activity(action="rag_reset", summary=f"Collection '{store.collection}' was reset")
    except Exception as exc:
        logger.warning("Could not clear document records: %s", exc)

    return {"status": "reset", "collection": store.collection, "total_chunks": 0}


# ─────────────────────────────────────────────
# Analytics & history
# ─────────────────────────────────────────────

@app.get("/api/analytics/dashboard", tags=["Analytics"], dependencies=[TEACHER])
def dashboard_analytics():
    try:
        from database.repository import Repository

        return Repository.get_dashboard_stats()
    except Exception as exc:
        logger.warning("Analytics error: %s", exc)
        return {
            "total_evaluations": 0,
            "average_score": 0.0,
            "average_similarity": 0.0,
            "average_confidence": 0.0,
            "average_processing_time_ms": 0.0,
            "today_evaluations": 0,
            "week_evaluations": 0,
            "needs_review_count": 0,
            "reviewed_count": 0,
            "overridden_count": 0,
            "ai_teacher_mae": None,
            "documents_indexed": 0,
            "total_chunks": 0,
            "grade_distribution": {},
            "score_distribution": {},
            "top_missed_concepts": [],
            "weekly_trend": [],
        }


@app.get("/api/evaluations/history", tags=["Analytics"])
def evaluation_history(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(require_student),
):
    try:
        from database.repository import Repository

        # Students only ever see their own evaluations.
        owner = None if principal.at_least("teacher") else principal.id
        evaluations = Repository.get_evaluations(limit=limit, offset=offset, user_id=owner)
        return {"count": len(evaluations), "evaluations": [e.to_summary_dict() for e in evaluations]}
    except Exception as exc:
        logger.warning("History error: %s", exc)
        return {"count": 0, "evaluations": []}


@app.get("/api/evaluations/{evaluation_id}", tags=["Analytics"])
def get_evaluation(evaluation_id: str, principal: Principal = Depends(require_student)):
    data = _visible_evaluation(evaluation_id, principal).to_dict()
    if principal.at_least("teacher"):
        return data
    from app.assessments import student_evaluation_view

    return student_evaluation_view(data)


# ─────────────────────────────────────────────
# Teacher review & calibration
# ─────────────────────────────────────────────

@app.get("/api/review/queue", tags=["Review"], dependencies=[TEACHER])
def review_queue(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Flagged evaluations waiting for a teacher, oldest first (full details)."""
    from database.repository import Repository

    evaluations = Repository.get_review_queue(limit=limit, offset=offset)
    return {
        "pending": Repository.count_review_queue(),
        "count": len(evaluations),
        "evaluations": [e.to_dict() for e in evaluations],
    }


@app.post("/api/evaluations/{evaluation_id}/review", tags=["Review"])
def review_evaluation(evaluation_id: str, request: ReviewRequest, principal: Principal = Depends(require_teacher)):
    """
    Approve the AI score or replace it with the teacher's. Reviewed answers
    become grading examples for later answers to the same question and
    training data for calibration.
    """
    from database.repository import Repository

    score = None
    if request.action == "override":
        if request.teacher_marks is not None:
            current = Repository.get_evaluation_by_id(evaluation_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Evaluation not found.")
            max_marks = current.max_marks or 10.0
            if request.teacher_marks > max_marks:
                raise HTTPException(status_code=400, detail=f"Marks cannot exceed {max_marks:g}.")
            score = request.teacher_marks / max_marks * 10
        elif request.teacher_score is not None:
            score = request.teacher_score
        else:
            raise HTTPException(status_code=400, detail="Give teacher_marks or teacher_score to override.")
    reviewer = request.reviewer or (None if principal.anonymous else principal.display_name)
    evaluation = Repository.submit_review(evaluation_id, score, request.feedback, reviewer)
    if evaluation is None:
        raise HTTPException(status_code=404, detail="Evaluation not found.")
    return {"evaluation_id": evaluation.id, **evaluation.review_dict()}


@app.get("/api/calibration", tags=["Review"], dependencies=[TEACHER])
def calibration_status():
    """Saved calibrations and whether each is currently applied."""
    from app.calibration import active_calibration, load_calibration

    current = get_settings()
    families = load_calibration()
    return {
        "enabled": current.use_calibration,
        "min_samples": current.calibration_min_samples,
        "families": families,
        "active": {
            "llm": active_calibration("gemini") is not None,
            "rule-based": active_calibration("rule-based") is not None,
        },
    }


@app.post("/api/calibration/fit", tags=["Review"], dependencies=[TEACHER])
def fit_calibration_endpoint(request: CalibrationFitRequest):
    """Fit score calibration from teacher-reviewed evaluations."""
    from app.calibration import fit_by_family, rows_from_reviews, save_calibration

    rows = rows_from_reviews()
    if not rows:
        raise HTTPException(status_code=400, detail="No teacher-reviewed evaluations to learn from yet.")
    reports = fit_by_family(rows, source=f"teacher reviews ({len(rows)})")
    saved = False
    if request.save:
        usable = {f: r for f, r in reports.items() if r.get("improves")}
        if usable:
            save_calibration(usable)
            saved = True
    return {"rows": len(rows), "saved": saved, "reports": reports}


@app.delete("/api/calibration", tags=["Review"], dependencies=[TEACHER])
def clear_calibration_endpoint(family: Optional[Literal["llm", "rule-based"]] = Query(None)):
    """Remove a saved calibration (or all) and return to the default formula."""
    from app.calibration import clear_calibration

    clear_calibration(family)
    return {"cleared": family or "all"}


@app.get("/api/evaluations/{evaluation_id}/report.pdf", tags=["Analytics"])
def evaluation_report(evaluation_id: str, principal: Principal = Depends(require_student)):
    """PDF report for one stored evaluation."""
    from fastapi.responses import Response

    from app.report_generator import generate_evaluation_pdf

    data = _visible_evaluation(evaluation_id, principal).to_dict()
    if not principal.at_least("teacher"):
        from app.assessments import student_evaluation_view

        data = {**data, **student_evaluation_view(data)}
    return Response(
        generate_evaluation_pdf(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="evaluation-{evaluation_id[:8]}.pdf"'},
    )


@app.get("/api/activity/recent", tags=["Analytics"], dependencies=[TEACHER])
def recent_activity(limit: int = Query(15, ge=1, le=50)):
    try:
        from database.repository import Repository

        activities = Repository.get_recent_activity(limit=limit)
        return {"count": len(activities), "activities": [a.to_dict() for a in activities]}
    except Exception as exc:
        logger.warning("Activity log error: %s", exc)
        return {"count": 0, "activities": []}


@app.get("/api/documents", tags=["Analytics"], dependencies=[TEACHER])
def get_documents(limit: int = Query(20, ge=1, le=100), collection: Optional[str] = Query(None)):
    try:
        from database.repository import Repository

        name = normalize_collection_name(collection) if collection else None
        documents = Repository.get_documents(limit=limit, collection=name)
        return {"count": len(documents), "documents": [d.to_dict() for d in documents]}
    except InvalidCollectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.warning("Documents error: %s", exc)
        return {"count": 0, "documents": []}


@app.get("/api/search", tags=["Analytics"], dependencies=[TEACHER])
def search_evaluations(q: str = Query(..., min_length=2), limit: int = Query(20, ge=1, le=50)):
    try:
        from database.repository import Repository

        results = Repository.search_evaluations(query=q, limit=limit)
        return {"count": len(results), "results": [e.to_summary_dict() for e in results]}
    except Exception as exc:
        logger.warning("Search error: %s", exc)
        return {"count": 0, "results": []}


# ─────────────────────────────────────────────
# Dataset
# ─────────────────────────────────────────────

@app.get("/dataset", tags=["Data"], dependencies=[TEACHER])
def get_dataset():
    data = _load_dataset()
    return {"count": len(data), "records": data}


@app.post("/dataset/evaluate", tags=["Data"], dependencies=[TEACHER])
def evaluate_dataset(request: DatasetEvaluateRequest):
    """Evaluate the first `max_records` records of the built-in dataset."""
    _validate_collection_or_400(request.collection)
    records = _load_dataset()[: request.max_records]
    results = evaluate_batch(
        records, api_key=request.api_key, collection=request.collection, provider=request.provider
    )
    return {"count": len(results), "results": results}


# ─────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────

def _evaluate_text_payload(request: EvaluateRequest, principal: Principal) -> dict:
    from app.ratelimit import check_evaluation_quota

    check_evaluation_quota(principal)
    result = evaluate_answer(
        user_id=principal.id,
        key_points=request.key_points,
        topic=request.topic,
        difficulty=request.difficulty,
        max_marks=request.max_marks,
        weights=request.weights,
        question=request.question,
        model_answer=request.model_answer,
        student_answer=request.student_answer,
        rubric=request.rubric,
        api_key=request.api_key,
        collection=request.collection,
        provider=request.provider,
    )
    _raise_for_evaluation_error(result)
    return result


def _visible_evaluation(evaluation_id: str, principal: Principal):
    """The evaluation if this caller may see it (teachers: all; students: their own)."""
    from database.repository import Repository

    evaluation = Repository.get_evaluation_by_id(evaluation_id)
    if not evaluation or (not principal.at_least("teacher") and evaluation.user_id != principal.id):
        raise HTTPException(status_code=404, detail="Evaluation not found.")
    return evaluation


def _store_or_400(collection: Optional[str]):
    try:
        return get_vector_store(collection)
    except InvalidCollectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validate_collection_or_400(collection: Optional[str]) -> None:
    if collection:
        try:
            normalize_collection_name(collection)
        except InvalidCollectionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


def _load_dataset() -> list:
    path = Path(settings.dataset_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save_upload(file: UploadFile, suffix: str) -> Path:
    from app.uploads import save_upload

    return save_upload(file, suffix)


def _extract_uploaded_pages(file: UploadFile, engine: Optional[str] = None):
    """OCR an upload. Returns (pages, info about the engine used)."""
    from ocr import extract_answer_pages

    suffix = Path(file.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="Uploaded file must have an extension.")

    temp_path = None
    try:
        temp_path = _save_upload(file, suffix)
        extraction = extract_answer_pages(temp_path, engine=engine)
        return extraction.pages, extraction.info()
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRPipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        file.file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()
