"""
app/main.py
-----------
FastAPI backend for ExplainGrade-AI.
Provides REST API endpoints for answer evaluation.
"""

import json
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.evaluator import evaluate_answer, evaluate_batch
from ocr import (
    OCRExtractor,
    OCRPipelineError,
    UnsupportedFileTypeError,
    split_pages_into_questions,
)
from rag import (
    Retriever,
    UnsupportedDocumentTypeError,
    chunk_text,
    get_shared_vector_store,
    load_document_text,
)

# ─────────────────────────────────────────────
# App Initialization
# ─────────────────────────────────────────────

app = FastAPI(
    title="ExplainGrade-AI",
    description="LLM-Based Descriptive Answer Evaluation System",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Allow all origins for demo purposes
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────
# Request / Response Models
# ─────────────────────────────────────────────

class EvaluateRequest(BaseModel):
    question: str         = Field(..., min_length=5,  example="What is photosynthesis?")
    model_answer: str     = Field(..., min_length=10, example="Photosynthesis converts sunlight into glucose...")
    student_answer: str   = Field(..., min_length=2,  example="Plants make food using sunlight.")
    rubric: Optional[str] = Field(None, description="Optional teacher rubric for criterion-based evaluation")
    api_key: Optional[str] = Field(None, description="Optional OpenAI API key")


class BatchEvaluateRequest(BaseModel):
    records: list         = Field(..., description="List of {question, model_answer, student_answer} dicts")
    api_key: Optional[str] = Field(None)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, example="Explain photosynthesis in plants")
    top_k: int = Field(5, ge=1, le=20)


# ─────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────

@app.get("/", tags=["Health"])
def root():
    """Health check endpoint."""
    return {
        "status": "ok",
        "message": "ExplainGrade-AI API is running.",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy", "version": "1.0.0"}


@app.post("/evaluate", tags=["Evaluation"])
def evaluate(request: EvaluateRequest):
    """
    Evaluate a single student answer against a model answer.

    Returns:
      - Final hybrid score (0–10)
      - Similarity score
      - LLM score
      - Grade
      - Missing concepts
      - Strengths
      - Detailed feedback
    """
    return _evaluate_text_payload(request)


@app.post("/evaluate/text", tags=["Evaluation"])
def evaluate_text(request: EvaluateRequest):
    """
    Evaluate a plain-text student answer against a model answer and optional rubric.
    """
    return _evaluate_text_payload(request)


@app.post("/evaluate/file", tags=["Evaluation"])
async def evaluate_file(
    file: UploadFile = File(...),
    question: str = Form(...),
    model_answer: str = Form(...),
    rubric: Optional[str] = Form(None),
    api_key: Optional[str] = Form(None),
    split_questions: bool = Form(True),
):
    """
    Extract text from an uploaded answer file and evaluate it.

    When Q1/Q2-style markers are detected and split_questions is true, each
    detected answer is evaluated separately. The full OCR text and per-page OCR
    output are returned either way.
    """
    pages = await _extract_uploaded_pages(file)
    page_payload = [
        {"page_number": page.page_number, "text": page.text}
        for page in pages
    ]
    full_text = "\n\n".join(page["text"] for page in page_payload if page["text"]).strip()
    questions = split_pages_into_questions(pages) if split_questions else []

    if questions:
        evaluations = []
        for question_answer in questions:
            result = evaluate_answer(
                question=question,
                model_answer=model_answer,
                student_answer=question_answer.answer,
                rubric=rubric,
                api_key=api_key,
            )
            if "error" in result:
                raise HTTPException(status_code=400, detail=result["error"])
            evaluations.append(
                {
                    **question_answer.to_dict(),
                    "evaluation": result,
                }
            )

        return {
            "filename": file.filename,
            "mode": "question_split",
            "page_count": len(page_payload),
            "text": full_text,
            "pages": page_payload,
            "evaluations": evaluations,
        }

    result = evaluate_answer(
        question=question,
        model_answer=model_answer,
        student_answer=full_text,
        rubric=rubric,
        api_key=api_key,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    return {
        "filename": file.filename,
        "mode": "full_text",
        "page_count": len(page_payload),
        "text": full_text,
        "pages": page_payload,
        "evaluation": result,
    }


@app.post("/evaluate/batch", tags=["Evaluation"])
def batch_evaluate(request: BatchEvaluateRequest):
    """
    Evaluate multiple student answers in batch.
    """
    if not request.records:
        raise HTTPException(status_code=400, detail="No records provided.")

    results = evaluate_batch(request.records, api_key=request.api_key)
    return {"count": len(results), "results": results}


@app.post("/ocr/extract", tags=["OCR"])
async def extract_ocr_text(file: UploadFile = File(...)):
    """
    Extract text from an uploaded PDF or image using the OCR pipeline.
    """
    pages = await _extract_uploaded_pages(file)
    page_payload = [
        {"page_number": page.page_number, "text": page.text}
        for page in pages
    ]
    questions = split_pages_into_questions(pages)
    return {
        "filename": file.filename,
        "page_count": len(page_payload),
        "text": "\n\n".join(page["text"] for page in page_payload if page["text"]).strip(),
        "pages": page_payload,
        "questions": [question.to_dict() for question in questions],
    }


@app.post("/teacher-documents/upload", tags=["RAG"])
async def upload_teacher_document(
    file: UploadFile = File(...),
    chunk_size: int = Query(900, ge=200, le=3000),
    overlap: int = Query(120, ge=0, le=500),
):
    """
    Upload a teacher/reference document, embed its chunks, and store them in FAISS.
    """
    suffix = Path(file.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="Uploaded file must have an extension.")

    temp_path = None
    try:
        with NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            shutil.copyfileobj(file.file, temp_file)
            temp_path = Path(temp_file.name)

        text = load_document_text(temp_path)
        chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
        result = get_shared_vector_store().add_document(
            chunks=chunks,
            source=file.filename or temp_path.name,
        )
    except UnsupportedDocumentTypeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRPipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        await file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()

    return {
        **result,
        "characters_extracted": len(text),
    }


@app.post("/rag/retrieve", tags=["RAG"])
def retrieve_teacher_context(request: RetrieveRequest):
    """
    Retrieve the most relevant teacher-reference chunks for a query.
    """
    try:
        results = Retriever().retrieve(query=request.query, limit=request.top_k)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"count": len(results), "results": results}


@app.get("/rag/status", tags=["RAG"])
def rag_status():
    try:
        store = get_shared_vector_store()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "total_chunks": store.count,
        "documents": sorted({chunk.document_id for chunk in store.chunks}),
    }


@app.delete("/rag/reset", tags=["RAG"])
def reset_rag_index():
    try:
        get_shared_vector_store().reset()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"status": "reset", "total_chunks": 0}


@app.get("/dataset", tags=["Data"])
def get_dataset():
    """Return the built-in sample dataset."""
    dataset_path = Path("data/dataset.json")
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")
    with open(dataset_path) as f:
        data = json.load(f)
    return {"count": len(data), "records": data}


@app.get("/dataset/evaluate", tags=["Data"])
def evaluate_dataset(
    max_records: int = Query(5, ge=1, le=15, description="Max records to evaluate"),
    api_key: Optional[str] = Query(None),
):
    """
    Run evaluation on the built-in dataset and return results.
    """
    dataset_path = Path("data/dataset.json")
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    with open(dataset_path) as f:
        data = json.load(f)

    records = data[:max_records]
    results = evaluate_batch(records, api_key=api_key)
    return {"count": len(results), "results": results}


def _evaluate_text_payload(request: EvaluateRequest) -> dict:
    result = evaluate_answer(
        question=request.question,
        model_answer=request.model_answer,
        student_answer=request.student_answer,
        rubric=request.rubric,
        api_key=request.api_key,
    )

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    return result


async def _extract_uploaded_pages(file: UploadFile):
    suffix = Path(file.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="Uploaded file must have an extension.")

    temp_path = None
    try:
        with NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            shutil.copyfileobj(file.file, temp_file)
            temp_path = Path(temp_file.name)

        return OCRExtractor().extract_pages(temp_path)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRPipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        await file.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()
