"""Question bank → assignment → student attempt → teacher review, end to end over HTTP."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.auth import hash_password
from config import reset_settings
from database.repository import Repository

PASSWORD = "long-enough-pass"
QUESTION = {
    "text": "What is a deadlock? Explain the four necessary conditions.",
    "topic": "Operating Systems", "difficulty": "medium", "max_marks": 5,
    "reference_answer": "Processes blocked forever, each holding a resource and waiting for another. "
                        "Conditions: mutual exclusion, hold and wait, no preemption, circular wait.",
    "key_points": ["Mutual exclusion", "Hold and wait", "No preemption", "Circular wait"],
    "notes": "Full marks need all four conditions.",
}
ANSWER = "A deadlock is when processes wait for each other forever. It needs mutual exclusion and circular wait."


@pytest.fixture
def setup(monkeypatch, recording_provider):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    reset_settings()
    from app.ratelimit import reset

    reset()
    for name, role in [("teach", "teacher"), ("asha", "student"), ("ravi", "student")]:
        Repository.create_user(name, hash_password(PASSWORD), name.title(), role)
    with TestClient(main.app, raise_server_exceptions=False) as client:
        def headers(name):
            r = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
            return {"Authorization": f"Bearer {r.json()['access_token']}"}

        yield client, {n: headers(n) for n in ("teach", "asha", "ravi")}, recording_provider


def _question(client, h, **extra):
    resp = client.post("/api/questions", json={**QUESTION, **extra}, headers=h["teach"])
    assert resp.status_code == 200, resp.text
    return resp.json()


def _assignment(client, h, qids, **extra):
    resp = client.post("/api/assignments", json={"title": "OS quiz", "question_ids": qids, "publish": True, **extra},
                       headers=h["teach"])
    assert resp.status_code == 200, resp.text
    return resp.json()


def _answer(client, h, who, aid, qid, text=ANSWER):
    return client.post(f"/api/student/assignments/{aid}/questions/{qid}/attempts", json={"answer": text}, headers=h[who])


def test_question_bank_is_teacher_only(setup):
    client, h, _ = setup
    q = _question(client, h)
    assert q["key_points"] == QUESTION["key_points"] and q["weights"]["correctness"] == 30
    assert client.get("/api/questions", headers=h["asha"]).status_code == 403
    assert client.post("/api/questions", json=QUESTION, headers=h["asha"]).status_code == 403
    listed = client.get("/api/questions", params={"topic": "Operating Systems"}, headers=h["teach"]).json()
    assert listed["count"] == 1
    patched = client.patch(f"/api/questions/{q['id']}", json={"weights": {"correctness": 3, "completeness": 1}},
                           headers=h["teach"]).json()
    assert patched["weights"]["correctness"] == 75.0 and patched["custom_weights"]
    assert client.post("/api/questions", json={**QUESTION, "weights": {"nope": 1}}, headers=h["teach"]).status_code == 400


def test_students_see_published_assignments_without_answer_keys(setup):
    client, h, _ = setup
    q = _question(client, h)
    draft = client.post("/api/assignments", json={"title": "Draft", "question_ids": [q["id"]]}, headers=h["teach"]).json()
    published = _assignment(client, h, [q["id"]])

    mine = client.get("/api/student/assignments", headers=h["asha"]).json()["assignments"]
    assert [a["id"] for a in mine] == [published["id"]]
    assert client.get(f"/api/student/assignments/{draft['id']}", headers=h["asha"]).status_code == 404
    detail = client.get(f"/api/student/assignments/{published['id']}", headers=h["asha"]).json()
    question = detail["questions"][0]
    assert "reference_answer" not in question and "key_points" not in question and "notes" not in question
    assert question["my_attempt"] is None


def test_submit_evaluates_with_the_questions_answer_key(setup):
    client, h, provider = setup
    q = _question(client, h)
    a = _assignment(client, h, [q["id"]])

    resp = _answer(client, h, "asha", a["id"], q["id"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    prompt = provider.calls[-1]["user"]
    assert "Full marks need all four conditions." in prompt and "- Circular wait" in prompt
    assert "Maximum marks: 5" in prompt and "Difficulty: medium" in prompt

    attempt = body["attempt"]
    assert body["duplicate"] is False
    assert attempt["max_marks"] == 5 and attempt["marks"] == pytest.approx(3.75)  # 7.5/10 of 5
    evaluation = attempt["evaluation"]
    assert evaluation["scores"]["breakdown"]["verdict"] == "partially_correct"
    assert "integrity" not in evaluation and "pipeline_trace" not in evaluation  # student view is sanitised
    assert "reference_answer" not in attempt["question"]


def test_duplicate_and_resubmission_rules(setup):
    client, h, provider = setup
    q = _question(client, h)
    a = _assignment(client, h, [q["id"]])
    first = _answer(client, h, "asha", a["id"], q["id"]).json()

    again = _answer(client, h, "asha", a["id"], q["id"], ANSWER.upper() + "  ").json()  # same text, other case/spacing
    assert again["duplicate"] is True and again["attempt"]["id"] == first["attempt"]["id"]
    assert len(provider.calls) == 1  # not graded twice

    different = _answer(client, h, "asha", a["id"], q["id"], ANSWER + " Also no preemption.")
    assert different.status_code == 409

    b = _assignment(client, h, [q["id"]], allow_resubmission=True)
    _answer(client, h, "asha", b["id"], q["id"])
    second = _answer(client, h, "asha", b["id"], q["id"], ANSWER + " Also hold and wait.").json()
    assert second["attempt"]["attempt_number"] == 2


def test_due_date_and_unpublished_assignments(setup):
    client, h, _ = setup
    q = _question(client, h)
    past = (datetime.utcnow() - timedelta(days=1)).isoformat()
    overdue = _assignment(client, h, [q["id"]], due_at=past)
    assert _answer(client, h, "asha", overdue["id"], q["id"]).status_code == 400
    hidden = client.post("/api/assignments", json={"title": "Hidden", "question_ids": [q["id"]]}, headers=h["teach"]).json()
    assert _answer(client, h, "asha", hidden["id"], q["id"]).status_code == 404


def test_practice_questions(setup):
    client, h, _ = setup
    closed = _question(client, h)
    open_q = _question(client, h, text="What is the difference between a process and a thread?", is_practice=True)
    listed = client.get("/api/practice/questions", headers=h["asha"]).json()["questions"]
    assert [q["id"] for q in listed] == [open_q["id"]] and "reference_answer" not in listed[0]
    ok = client.post(f"/api/practice/questions/{open_q['id']}/attempts", json={"answer": ANSWER}, headers=h["asha"])
    assert ok.status_code == 200 and ok.json()["attempt"]["assignment"] is None
    assert client.post(f"/api/practice/questions/{closed['id']}/attempts", json={"answer": ANSWER},
                       headers=h["asha"]).status_code == 404


def test_model_answer_is_hidden_when_assignment_says_so(setup):
    client, h, provider = setup
    provider.reply = {**provider.reply, "model_answer": "The model answer."}
    q = _question(client, h, reference_answer=None)
    hidden = _assignment(client, h, [q["id"]], reveal_model_answer=False)
    shown = _assignment(client, h, [q["id"]], reveal_model_answer=True, title="Shown")
    a1 = _answer(client, h, "asha", hidden["id"], q["id"]).json()["attempt"]
    a2 = _answer(client, h, "ravi", shown["id"], q["id"]).json()["attempt"]
    assert a1["evaluation"]["feedback"]["model_answer"] == ""
    assert a2["evaluation"]["feedback"]["model_answer"] == "The model answer."


def test_hidden_model_answer_stays_hidden_on_generic_evaluation_endpoints(setup):
    client, h, provider = setup
    provider.reply = {**provider.reply, "model_answer": "The model answer."}
    q = _question(client, h)
    hidden = _assignment(client, h, [q["id"]], reveal_model_answer=False)
    attempt = _answer(client, h, "asha", hidden["id"], q["id"]).json()["attempt"]
    evaluation_id = attempt["evaluation"]["id"]

    student = client.get(f"/api/evaluations/{evaluation_id}", headers=h["asha"]).json()
    assert student["feedback"]["model_answer"] == ""
    assert student["model_answer"] == ""
    assert "integrity" not in student
    assert QUESTION["reference_answer"] not in str(student)

    pdf = client.get(f"/api/evaluations/{evaluation_id}/report.pdf", headers=h["asha"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    teacher = client.get(f"/api/evaluations/{evaluation_id}", headers=h["teach"]).json()
    assert teacher["model_answer"] == QUESTION["reference_answer"]
    assert client.get(f"/api/evaluations/{evaluation_id}", headers=h["ravi"]).status_code == 404


def test_students_cannot_read_each_others_attempts(setup):
    client, h, _ = setup
    q = _question(client, h)
    a = _assignment(client, h, [q["id"]])
    attempt_id = _answer(client, h, "asha", a["id"], q["id"]).json()["attempt"]["id"]
    assert client.get(f"/api/attempts/{attempt_id}", headers=h["asha"]).status_code == 200
    assert client.get(f"/api/attempts/{attempt_id}", headers=h["ravi"]).status_code == 404
    assert client.get("/api/attempts", headers=h["ravi"]).json()["count"] == 0
    teacher_view = client.get(f"/api/attempts/{attempt_id}", headers=h["teach"]).json()
    assert "integrity" in teacher_view["evaluation"] and teacher_view["question"]["reference_answer"]


def test_peer_copy_is_flagged_for_teacher_only(setup):
    client, h, _ = setup
    q = _question(client, h)
    a = _assignment(client, h, [q["id"]])
    long_answer = ("Each process grabs one printer or scanner and then politely waits for the other device "
                   "which never arrives, so the whole system freezes until someone intervenes manually.")
    first = _answer(client, h, "asha", a["id"], q["id"], long_answer).json()["attempt"]
    copied = _answer(client, h, "ravi", a["id"], q["id"], long_answer + " The end.").json()["attempt"]

    assert copied["needs_review"] is True and copied["verdict"] == "copied"
    assert not any("student" in r.lower() for r in copied["evaluation"]["review_reasons"])
    teacher_view = client.get(f"/api/attempts/{copied['id']}", headers=h["teach"]).json()
    assert teacher_view["flags"]["copied_from_attempt"] == first["id"]


def test_teacher_submissions_grid_and_marks_override(setup):
    client, h, _ = setup
    q1 = _question(client, h)
    q2 = _question(client, h, text="Explain the difference between TCP and UDP briefly.", max_marks=10,
                   topic="Computer Networks")
    a = _assignment(client, h, [q1["id"], q2["id"]])
    attempt = _answer(client, h, "asha", a["id"], q1["id"]).json()["attempt"]

    grid = client.get(f"/api/assignments/{a['id']}/submissions", headers=h["teach"]).json()
    row = grid["rows"][0]
    assert row["student"]["name"] == "Asha" and row["cells"][1] is None and row["max_total"] == 15

    evaluation_id = attempt["evaluation"]["id"]
    assert client.post(f"/api/evaluations/{evaluation_id}/review",
                       json={"action": "override", "teacher_marks": 9}, headers=h["teach"]).status_code == 400
    ok = client.post(f"/api/evaluations/{evaluation_id}/review",
                     json={"action": "override", "teacher_marks": 4.5, "feedback": "Good, missing no preemption."},
                     headers=h["teach"])
    assert ok.status_code == 200
    after = client.get(f"/api/attempts/{attempt['id']}", headers=h["asha"]).json()
    assert after["marks"] == 4.5 and after["reviewed"] is True
    assert after["evaluation"]["review"]["teacher_feedback"] == "Good, missing no preemption."
    assert client.post(f"/api/evaluations/{evaluation_id}/review", json={"action": "approve"},
                       headers=h["asha"]).status_code == 403


def test_assignment_gradebook_csv(setup):
    client, h, _ = setup
    q1, q2 = _question(client, h), _question(client, h, text="Explain paging and the role of the page table.")
    a = _assignment(client, h, [q1["id"], q2["id"]])
    assert _answer(client, h, "asha", a["id"], q1["id"]).status_code == 200
    resp = client.get(f"/api/assignments/{a['id']}/gradebook.csv", headers=h["teach"])
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    lines = resp.text.strip().splitlines()
    assert lines[0].startswith("Student,Username,Q1 (/5),Q2 (/5),Total (/10)")
    assert lines[1].startswith("Asha,asha,") and ",," in lines[1]   # Q2 unanswered → empty cell
    assert client.get(f"/api/assignments/{a['id']}/gradebook.csv", headers=h["asha"]).status_code == 403
    assert client.get("/api/assignments/nope/gradebook.csv", headers=h["teach"]).status_code == 404


def test_progress_and_overview(setup):
    client, h, _ = setup
    q = _question(client, h, is_practice=True)
    client.post(f"/api/practice/questions/{q['id']}/attempts", json={"answer": ANSWER}, headers=h["asha"])
    progress = client.get("/api/student/progress", headers=h["asha"]).json()
    assert progress["answered"] == 1 and progress["topics"][0]["topic"] == "Operating Systems"
    overview = client.get("/api/teacher/overview", headers=h["teach"]).json()
    assert overview["attempts"] == 1 and overview["students"] == 2 and overview["questions"] == 1
    assert client.get("/api/teacher/overview", headers=h["asha"]).status_code == 403


def test_student_rate_limit(setup, monkeypatch):
    client, h, _ = setup
    monkeypatch.setenv("STUDENT_EVALUATIONS_PER_HOUR", "2")
    reset_settings()
    q = _question(client, h, is_practice=True)
    codes = [client.post(f"/api/practice/questions/{q['id']}/attempts", json={"answer": f"{ANSWER} {i} extra words"},
                         headers=h["asha"]).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_no_ai_means_no_attempt_is_stored(setup, monkeypatch):
    client, h, provider = setup
    from app.llm.providers import ProviderError

    q = _question(client, h, is_practice=True)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("ALLOW_RULE_BASED_FALLBACK", "false")
    reset_settings()
    resp = client.post(f"/api/practice/questions/{q['id']}/attempts", json={"answer": ANSWER}, headers=h["asha"])
    assert resp.status_code == 503 and "No score was produced" in resp.json()["detail"]
    assert client.get("/api/attempts", headers=h["asha"]).json()["count"] == 0

    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    reset_settings()
    provider.error = ProviderError("gemini", "service down")
    resp = client.post(f"/api/practice/questions/{q['id']}/attempts", json={"answer": ANSWER}, headers=h["asha"])
    assert resp.status_code == 502


def test_invalid_answers_are_rejected_with_reasons(setup):
    client, h, _ = setup
    q = _question(client, h, is_practice=True)
    url = f"/api/practice/questions/{q['id']}/attempts"
    assert client.post(url, json={"answer": "   "}, headers=h["asha"]).status_code == 400
    assert client.post(url, json={"answer": "ok"}, headers=h["asha"]).status_code == 400
    assert client.post(url, json={"answer": "x " * 15000}, headers=h["asha"]).status_code == 422


def test_signup_creates_students_only(setup, monkeypatch):
    client, _, _ = setup
    resp = client.post("/api/auth/register", json={"username": "neha", "display_name": "Neha", "password": PASSWORD})
    assert resp.status_code == 200 and resp.json()["user"]["role"] == "student" and resp.json()["access_token"]
    assert client.post("/api/auth/register", json={"username": "neha", "display_name": "N", "password": PASSWORD}).status_code == 409
    assert client.post("/api/auth/register", json={"username": "weak", "display_name": "W", "password": "short"}).status_code == 400
    monkeypatch.setenv("ALLOW_STUDENT_SIGNUP", "false")
    reset_settings()
    assert client.post("/api/auth/register", json={"username": "late", "display_name": "L", "password": PASSWORD}).status_code == 403


def test_draft_reference_needs_ai(setup, monkeypatch):
    client, h, _ = setup
    monkeypatch.setenv("GEMINI_API_KEY", "")
    reset_settings()
    resp = client.post("/api/questions/draft-reference", json={"text": "What is a semaphore?"}, headers=h["teach"])
    assert resp.status_code == 503


def test_rubric_endpoint(setup):
    client, h, _ = setup
    body = client.get("/api/rubric", headers=h["asha"]).json()
    assert [c["key"] for c in body["criteria"]][0] == "correctness"
    assert {"key": "incorrect", "label": "Incorrect", "cap": 3.0} in body["verdicts"]
