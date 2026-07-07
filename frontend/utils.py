import requests
import pandas as pd
from pathlib import Path
from typing import Union, Optional, Tuple, Dict, Any

BACKEND_URL = "http://localhost:8000"

def safe_evaluate_answer(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    api_key: Optional[str] = None,
) -> dict:
    try:
        payload = {
            "question": question,
            "model_answer": model_answer,
            "student_answer": student_answer,
            "rubric": rubric or None,
            "api_key": api_key or None,
        }
        response = requests.post(f"{BACKEND_URL}/evaluate", json=payload, timeout=30)
        if response.status_code != 200:
            try:
                err_detail = response.json().get("detail", response.text)
            except Exception:
                err_detail = response.text
            return {"error": f"API Error ({response.status_code}): {err_detail}"}
        return response.json()
    except Exception as exc:
        return {"error": f"Connection Error: {str(exc)}"}

def extract_uploaded_text_and_pages(uploaded_file) -> dict:
    suffix = Path(uploaded_file.name).suffix.lower()
    uploaded_file.seek(0)

    if suffix == ".txt":
        return {
            "text": uploaded_file.read().decode("utf-8", errors="ignore").strip(),
            "pages": [],
            "questions": [],
        }

    if suffix == ".csv":
        df = pd.read_csv(uploaded_file)
        return {
            "text": df.to_csv(index=False).strip(),
            "pages": [],
            "questions": [],
        }

    try:
        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
        response = requests.post(f"{BACKEND_URL}/ocr/extract", files=files, timeout=60)
        if response.status_code != 200:
            try:
                err_detail = response.json().get("detail", response.text)
            except Exception:
                err_detail = response.text
            raise RuntimeError(f"OCR Server Error ({response.status_code}): {err_detail}")
        
        return response.json()
    except Exception as exc:
        raise RuntimeError(f"OCR Pipeline Error: {str(exc)}")

def index_teacher_document(uploaded_file, chunk_size: int, overlap: int) -> dict:
    try:
        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
        params = {"chunk_size": chunk_size, "overlap": overlap}
        response = requests.post(
            f"{BACKEND_URL}/teacher-documents/upload",
            files=files,
            params=params,
            timeout=60
        )
        if response.status_code != 200:
            try:
                err_detail = response.json().get("detail", response.text)
            except Exception:
                err_detail = response.text
            raise RuntimeError(f"Indexing Server Error ({response.status_code}): {err_detail}")
        return response.json()
    except Exception as exc:
        raise RuntimeError(f"Indexing Error: {str(exc)}")

def get_rag_status_api() -> Dict[str, Any]:
    try:
        response = requests.get(f"{BACKEND_URL}/rag/status", timeout=10)
        if response.status_code != 200:
            raise RuntimeError(f"Server Error {response.status_code}")
        return response.json()
    except Exception as exc:
        raise RuntimeError(f"Failed to fetch RAG Status: {str(exc)}")

def reset_rag_index_api() -> Dict[str, Any]:
    try:
        response = requests.delete(f"{BACKEND_URL}/rag/reset", timeout=10)
        if response.status_code != 200:
            raise RuntimeError(f"Server Error {response.status_code}")
        return response.json()
    except Exception as exc:
        raise RuntimeError(f"Failed to reset RAG Index: {str(exc)}")

def retrieve_rag_context_api(query: str, top_k: int = 5) -> list:
    try:
        payload = {"query": query, "top_k": top_k}
        response = requests.post(f"{BACKEND_URL}/rag/retrieve", json=payload, timeout=15)
        if response.status_code != 200:
            raise RuntimeError(f"Server Error {response.status_code}")
        return response.json().get("results", [])
    except Exception as exc:
        raise RuntimeError(f"Failed to retrieve context: {str(exc)}")
