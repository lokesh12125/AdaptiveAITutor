"""Exams: answer keys per question, sheet grading, totals, exports, analytics, copy check."""

import csv
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import exams
from database.repository import Repository

QUESTIONS = [
    {"number": 1, "question": "What is photosynthesis?",
     "model_answer": "Photosynthesis converts light energy, water and carbon dioxide into glucose and oxygen in chloroplasts.",
     "max_marks": 5, "rubric": "- Light energy (2 marks)\n- Products (3 marks)"},
    {"number": 2, "question": "What is the role of mitochondria?",
     "model_answer": "Mitochondria produce ATP through cellular respiration, releasing energy from glucose.",
     "max_marks": 5},
    {"number": 3, "question": "Define osmosis.",
     "model_answer": "Osmosis is the movement of water across a semi-permeable membrane.",
     "max_marks": 4},
]
SHEET = (
    "Q1. Plants use sunlight, water and carbon dioxide to make glucose and oxygen.\n"
    "Ans 2) Mitochondria make ATP by respiration, releasing energy from glucose.\n"
    "Q7 An answer to a question that is not on this exam."
)


@pytest.fixture
def client():
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def exam(client):
    resp = client.post("/api/exams", json={"title": "Biology test", "subject": "Biology", "questions": QUESTIONS})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_create_exam_validation(client):
    dup = [dict(QUESTIONS[0]), dict(QUESTIONS[0])]
    assert client.post("/api/exams", json={"title": "T", "questions": dup}).status_code == 400
    assert client.post("/api/exams", json={"title": "T", "questions": []}).status_code == 422
    assert client.post("/api/exams", json={"title": "T", "collection": "../x", "questions": QUESTIONS[:1]}).status_code == 400


def test_exam_round_trip(client, exam):
    assert exam["total_marks"] == 14
    assert [q["label"] for q in exam["questions"]] == ["Q1", "Q2", "Q3"]
    listed = client.get("/api/exams").json()["exams"][0]
    assert listed["question_count"] == 3 and listed["submission_count"] == 0


def test_each_answer_is_graded_against_its_own_question(client, exam, recording_provider):
    resp = client.post(f"/api/exams/{exam['id']}/submissions",
                       json={"student_name": "Asha Rao", "roll_number": "R01", "text": SHEET})
    assert resp.status_code == 200, resp.text
    detail = resp.json()

    prompts = [c["user"] for c in recording_provider.calls]
    assert len(prompts) == 2
    q1 = next(p for p in prompts if "What is photosynthesis?" in p)
    q2 = next(p for p in prompts if "role of mitochondria" in p)
    assert "Plants use sunlight" in q1 and "Mitochondria make ATP" not in q1
    assert "Mitochondria make ATP" in q2 and "chloroplasts" not in q2
    assert "Light energy (2 marks)" in q1  # Q1's own rubric

    answers = {a["label"]: a for a in detail["answers"]}
    assert answers["Q1"]["status"] == "graded" and answers["Q1"]["marks"] == pytest.approx(answers["Q1"]["score_10"] / 2, abs=0.01)
    assert answers["Q3"]["status"] == "unanswered" and answers["Q3"]["marks"] == 0
    assert detail["unmatched"] == [{"label": "Q7", "answer": "An answer to a question that is not on this exam."}]
    assert detail["max_total"] == 14
    assert detail["total_marks"] == pytest.approx(answers["Q1"]["marks"] + answers["Q2"]["marks"])


def test_answers_by_question_number(client, exam, recording_provider):
    detail = client.post(f"/api/exams/{exam['id']}/submissions", json={
        "student_name": "Ravi", "answers": {"3": "Water moves across a membrane by osmosis.", "Q1": "Plants make glucose from light."},
    }).json()
    statuses = {a["label"]: a["status"] for a in detail["answers"]}
    assert statuses == {"Q1": "graded", "Q2": "unanswered", "Q3": "graded"}


def test_unlabelled_sheet_is_rejected_for_multi_question_exam(client, exam):
    resp = client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "X", "text": "Just some text without labels."})
    assert resp.status_code == 400 and "labels" in resp.json()["detail"]


def test_unlabelled_sheet_is_fine_for_single_question_exam(client, recording_provider):
    exam = client.post("/api/exams", json={"title": "Quiz", "questions": QUESTIONS[:1]}).json()
    detail = client.post(f"/api/exams/{exam['id']}/submissions",
                         json={"student_name": "Mia", "text": "Plants turn sunlight into glucose."}).json()
    assert detail["answers"][0]["status"] == "graded"


def test_students_are_matched_by_roll_number(exam, recording_provider):
    first = exams.grade_submission(exam["id"], "Asha Rao", "R01", text=SHEET)
    second = exams.grade_submission(exam["id"], "Asha R.", "R01", text=SHEET)
    assert first["student"]["id"] == second["student"]["id"]


def test_teacher_review_updates_marks(client, exam, recording_provider):
    detail = client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "Asha", "text": SHEET}).json()
    q1 = next(a for a in detail["answers"] if a["label"] == "Q1")
    Repository.submit_review(q1["evaluation_id"], 2.0, "Too brief")

    updated = client.get(f"/api/submissions/{detail['id']}").json()
    new_q1 = next(a for a in updated["answers"] if a["label"] == "Q1")
    assert new_q1["marks"] == 1.0 and new_q1["reviewed"] and new_q1["teacher_feedback"] == "Too brief"


def test_gradebook_and_report_cards(client, exam, recording_provider):
    for name in ("Asha", "Ravi"):
        client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": name, "text": SHEET})

    gradebook = client.get(f"/api/exams/{exam['id']}/gradebook.csv")
    rows = list(csv.reader(io.StringIO(gradebook.text)))
    assert rows[0][:5] == ["Student", "Roll number", "Q1 (/5)", "Q2 (/5)", "Q3 (/4)"]
    assert [r[0] for r in rows[1:]] == ["Asha", "Ravi"]
    assert rows[1][4] == "—"  # Q3 unanswered

    submission_id = client.get(f"/api/exams/{exam['id']}/submissions").json()["submissions"][0]["id"]
    pdf = client.get(f"/api/submissions/{submission_id}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    archive = zipfile.ZipFile(io.BytesIO(client.get(f"/api/exams/{exam['id']}/report-cards.zip").content))
    assert sorted(archive.namelist()) == ["Asha.pdf", "Ravi.pdf"]


def test_class_analytics(client, exam, recording_provider):
    client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "Asha", "text": SHEET})
    client.post(f"/api/exams/{exam['id']}/submissions", json={
        "student_name": "Ravi", "text": SHEET + "\nQ3 Osmosis moves water across a membrane."})

    data = client.get(f"/api/exams/{exam['id']}/analytics").json()
    assert data["students"] == ["Asha", "Ravi"]
    assert len(data["question_matrix"]) == 2 and len(data["question_matrix"][0]) == 3
    assert data["question_matrix"][0][2] == 0.0  # Asha left Q3 blank
    assert data["criteria_columns"][0] == {"question": "Q1", "criterion": "Correctness"}
    assert len(data["criteria_columns"]) == 7 * 3  # seven rubric criteria for each answered question
    assert data["summary"]["students"] == 2
    assert data["missed_concepts"][0]["concept"] == "chlorophyll"
    assert data["weakest_criteria"]


def test_copy_check_flags_copied_answers_only():
    from config import get_settings

    settings = get_settings()
    model = "Photosynthesis converts light energy into glucose in chloroplasts."
    copied_a = "Plants trap sunbeams with green pigment and then bake sugar slowly inside their leafy kitchens every day."
    copied_b = "Plants trap sunbeams with green pigment and then bake sugar slowly inside their leafy kitchens."
    independent = "Using chlorophyll, a leaf absorbs light and makes glucose while giving off oxygen to the air."
    assert exams.compare_answers(copied_a, copied_b, model, 0.99, settings)["phrase_overlap"] >= 0.9
    assert exams.compare_answers(copied_a, independent, model, 0.8, settings) is None
    # Sharing only the model answer's wording is not copying.
    assert exams.compare_answers(model + " Yes.", model + " Indeed.", model, 0.99, settings) is None


def test_copy_check_endpoint(client, exam, recording_provider):
    copied = "Q1 Plants trap sunbeams with green pigment and then bake sugar slowly inside their leafy kitchens."
    client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "A", "text": copied})
    client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "B", "text": copied + " Done."})
    client.post(f"/api/exams/{exam['id']}/submissions", json={
        "student_name": "C", "text": "Q1 Using chlorophyll a leaf absorbs light and makes glucose while giving off oxygen."})

    data = client.get(f"/api/exams/{exam['id']}/copy-check").json()
    assert data["pairs_flagged"] == 1
    flag = data["flags"][0]
    assert {flag["student_a"], flag["student_b"]} == {"A", "B"} and flag["shared_phrases"]


def test_delete_exam_removes_submissions(client, exam, recording_provider):
    detail = client.post(f"/api/exams/{exam['id']}/submissions", json={"student_name": "A", "text": SHEET}).json()
    assert client.delete(f"/api/exams/{exam['id']}").status_code == 200
    assert client.get(f"/api/submissions/{detail['id']}").status_code == 404
    assert Repository.get_evaluation_by_id(detail["answers"][0]["evaluation_id"]) is None
    assert client.get(f"/api/exams/{exam['id']}").status_code == 404


def test_file_submission_uses_text_upload(client, exam, recording_provider):
    resp = client.post(
        f"/api/exams/{exam['id']}/submissions/file",
        files={"file": ("sheet.txt", SHEET.encode(), "text/plain")},
        data={"student_name": "Asha"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ocr"]["engine"] == "text" and body["extracted_text"].startswith("Q1.")


def test_question_rubric_can_be_updated(client, exam):
    resp = client.patch(f"/api/exams/{exam['id']}/questions/2", json={"rubric": "- ATP (5 marks)"})
    assert resp.status_code == 200 and resp.json()["rubric"] == "- ATP (5 marks)"
    assert client.patch(f"/api/exams/{exam['id']}/questions/9", json={"rubric": "x"}).status_code == 404
