import shutil

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.llm import router
from app.llm.schema import GeneratedRubric
from app.report_generator import generate_evaluation_pdf, generate_report_card_pdf, report_card_filename
from app.rubric_generator import format_rubric, generate_rubric
from config import reset_settings
from ocr.question_splitter import split_text_into_questions

MODEL = ("Photosynthesis converts light energy into chemical energy stored as glucose. "
         "It occurs in chloroplasts and uses carbon dioxide and water. Oxygen is released.")


class FakeRubricProvider:
    name = "gemini"
    model = "fake"

    def __init__(self, key, settings):
        pass

    def complete_structured(self, system, user, spec):
        assert spec.name == "generated_rubric"
        return GeneratedRubric.model_validate({"criteria": [
            {"criterion": "Energy conversion", "marks": 3, "description": "Light to chemical energy."},
            {"criterion": "Inputs", "marks": 1, "description": "CO2 and water."},
            {"criterion": "Products", "marks": 1, "description": "Glucose and oxygen."},
        ]})


def test_rubric_from_llm_is_scaled_to_max_marks(monkeypatch):
    monkeypatch.setitem(router.PROVIDERS, "gemini", FakeRubricProvider)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    reset_settings()

    rubric = generate_rubric("What is photosynthesis?", MODEL, max_marks=10)

    assert rubric["method"] == "gemini" and rubric["total_marks"] == 10
    assert [c["marks"] for c in rubric["criteria"]] == [6.0, 2.0, 2.0]
    assert rubric["rubric_text"].splitlines()[0] == "- Energy conversion (6 marks): Light to chemical energy."


def test_rubric_fallback_without_llm():
    rubric = generate_rubric("What is photosynthesis?", MODEL, max_marks=5)
    assert rubric["method"] == "rule-based" and rubric["total_marks"] == 5
    assert len(rubric["criteria"]) == 3 and rubric["warnings"]


def test_rubric_endpoint_validation():
    with TestClient(main.app) as client:
        assert client.post("/api/rubrics/generate", json={"question": "Q?", "model_answer": "x"}).status_code == 422
        ok = client.post("/api/rubrics/generate", json={"question": "What is it?", "model_answer": MODEL, "max_marks": 4})
        assert ok.status_code == 200 and ok.json()["total_marks"] == 4


def test_format_rubric():
    assert format_rubric([{"criterion": "A", "marks": 2.5, "description": ""}]) == "- A (2.5 marks)"


def test_evaluation_pdf_survives_markup_and_emoji():
    result = {
        "question": "Is 2 < 3 & 5 > 4? 🎓", "model_answer": "<b>yes</b>", "student_answer": "x < y && <script>",
        "scores": {"final_score": 7, "criteria_scores": [{"criterion": "a<b", "score": 5, "evidence": "x < y", "reason": "ok & fine"}]},
        "feedback": {"summary": "🏆 Good <i>", "strengths": ["<tag>"]},
    }
    assert generate_evaluation_pdf(result).startswith(b"%PDF")


def test_report_card_pdf_and_filename():
    detail = {
        "exam": {"title": "Unit <3> test", "subject": "Bio"},
        "student": {"name": "Asha Rao", "roll_number": "R/01"},
        "answers": [
            {"label": "Q1", "question": "What?", "status": "graded", "marks": 3, "max_marks": 5,
             "summary": "Good", "strengths": ["a"], "missing_concepts": ["b"], "reviewed": True,
             "teacher_feedback": "Nice & clear"},
            {"label": "Q2", "question": "Why?", "status": "unanswered", "marks": 0, "max_marks": 5},
        ],
        "total_marks": 3, "max_total": 10, "percentage": 30.0, "grade": "F",
        "unmatched": [{"label": "Q9", "answer": "x"}],
    }
    assert generate_report_card_pdf(detail).startswith(b"%PDF")
    assert report_card_filename(detail) == "R_01_Asha_Rao.pdf"


def test_answer_labels_include_ans_and_question_no():
    text = "Q1. One.\nAns 2) Two.\nQuestion No. 3: Three.\nAnswer 4\nFour, see answer 5 in the book."
    found = {q.question_id: q.answer for q in split_text_into_questions(text)}
    assert found == {"Q1": "One.", "Q2": "Two.", "Q3": "Three.", "Q4": "Four, see answer 5 in the book."}


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler pdftotext not installed")
def test_typed_pdf_text_is_read_without_ocr(tmp_path):
    from rag.document_loader import load_document_text

    pdf = tmp_path / "notes.pdf"
    pdf.write_bytes(generate_evaluation_pdf({"question": "Chlorophyll absorbs light energy in chloroplasts.",
                                             "scores": {}, "feedback": {}}))
    assert "Chlorophyll absorbs light energy" in load_document_text(pdf)
