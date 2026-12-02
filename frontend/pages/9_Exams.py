"""
frontend/pages/9_Exams.py
-------------------------
Create exams (questions with their own answer keys, rubrics and marks) and
grade whole answer sheets: typed, pasted, scanned or photographed.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)

from html import escape

import pandas as pd
import requests
import streamlit as st

from frontend.api import BACKEND, collection_selector, error_detail
from frontend.api import api
from frontend.components.jobs import job_panel, start_job
from frontend.components.ui import kpi_card, render_highlighted_answer, render_tags, styled_card

OCR_LABELS = {
    "auto": "Auto (vision LLM if configured, else Tesseract)",
    "vision": "Vision LLM (best for handwriting)",
    "tesseract": "Tesseract (printed text, nothing sent to an LLM)",
}


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Exams</div>
            <h1 style="font-size: 1.8rem;">📝 Exams & Answer Sheets</h1>
            <p>Set up an exam once, with an answer key for every question, then grade whole answer
            sheets. Each answer is matched to its question by its label (Q1, Ans 2, Question 3…).</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    grade_tab, class_tab, create_tab, manage_tab = st.tabs(
        ["🖊️ Grade one sheet", "👥 Grade a whole class", "➕ Create exam", "🗂️ Manage exams"])
    with grade_tab:
        _render_grading()
    with class_tab:
        _render_class_grading()
    with create_tab:
        _render_create()
    with manage_tab:
        _render_manage()


# ─────────────────────────────────────────────
# Create
# ─────────────────────────────────────────────

def _draft_rubric(i: int) -> None:
    question = st.session_state.get(f"q_{i}_question", "")
    answer = st.session_state.get(f"q_{i}_answer", "")
    marks = st.session_state.get(f"q_{i}_marks", 10.0)
    if len(question.strip()) < 3 or len(answer.strip()) < 3:
        st.session_state[f"q_{i}_note"] = ("warning", "Enter the question and model answer first.")
        return
    try:
        resp = api.post(
            f"{BACKEND}/api/rubrics/generate",
            json={"question": question, "model_answer": answer, "max_marks": marks},
            timeout=120,
        )
    except requests.RequestException as exc:
        st.session_state[f"q_{i}_note"] = ("error", f"Cannot reach the backend: {exc}")
        return
    if resp.status_code != 200:
        st.session_state[f"q_{i}_note"] = ("error", error_detail(resp))
        return
    body = resp.json()
    st.session_state[f"q_{i}_rubric"] = body["rubric_text"]
    note = f"Drafted by {body['method']}" + (f" ({body['model']})" if body.get("model") else "") + ". Edit as needed."
    if body.get("warnings"):
        note += " " + " ".join(body["warnings"])
    st.session_state[f"q_{i}_note"] = ("info", note)


def _render_create() -> None:
    with styled_card("➕ New exam", "Each question gets its own model answer, marks and (optional) rubric"):
        c1, c2 = st.columns([2, 1])
        title = c1.text_input("Exam title", placeholder="e.g. Biology — Unit 3 test", key="exam_title")
        subject = c2.text_input("Subject", placeholder="Biology", key="exam_subject")
        c3, c4 = st.columns([2, 1])
        with c3:
            collection = collection_selector("📚 Reference collection for grading", key="exam_collection")
        count = c4.number_input("Number of questions", 1, 30, 3, key="exam_count")

        for i in range(1, int(count) + 1):
            with st.expander(f"Question {i}", expanded=i == 1):
                st.text_area("Question", key=f"q_{i}_question", height=70)
                st.text_area("Model answer", key=f"q_{i}_answer", height=110)
                st.number_input("Marks", 0.5, 1000.0, 10.0, 0.5, key=f"q_{i}_marks")
                st.text_area("Rubric (optional)", key=f"q_{i}_rubric", height=110,
                             placeholder="- Criterion (marks): what a full answer shows")
                st.button("✨ Draft rubric from model answer", key=f"q_{i}_draft",
                          on_click=_draft_rubric, args=(i,))
                note = st.session_state.get(f"q_{i}_note")
                if note:
                    getattr(st, note[0])(note[1])

        if st.button("Create exam", type="primary", use_container_width=True):
            questions = []
            for i in range(1, int(count) + 1):
                q = st.session_state.get(f"q_{i}_question", "").strip()
                a = st.session_state.get(f"q_{i}_answer", "").strip()
                if not q or not a:
                    st.error(f"Question {i} needs a question and a model answer.")
                    return
                questions.append({
                    "number": i, "question": q, "model_answer": a,
                    "max_marks": st.session_state.get(f"q_{i}_marks", 10.0),
                    "rubric": st.session_state.get(f"q_{i}_rubric", "").strip() or None,
                })
            payload = {"title": title, "subject": subject or None, "collection": collection, "questions": questions}
            try:
                resp = api.post(f"{BACKEND}/api/exams", json=payload, timeout=30)
            except requests.RequestException as exc:
                st.error(f"Cannot reach the backend: {exc}")
                return
            if resp.status_code == 200:
                exam = resp.json()
                st.success(f"Created '{exam['title']}' with {len(exam['questions'])} questions "
                           f"({exam['total_marks']:g} marks). Grade answer sheets in the first tab.")
            else:
                st.error(f"Error ({resp.status_code}): {error_detail(resp)}")


# ─────────────────────────────────────────────
# Grade
# ─────────────────────────────────────────────

def _exam_picker(key: str):
    exams = _get("/api/exams", {}).get("exams", [])
    if not exams:
        st.info("No exams yet. Create one in the 'Create exam' tab.")
        return None
    labels = {e["id"]: f"{e['title']} · {e['question_count']} questions · {e['total_marks']:g} marks" for e in exams}
    exam_id = st.selectbox("Exam", list(labels), format_func=labels.get, key=key)
    return _get(f"/api/exams/{exam_id}", None)


def _render_grading() -> None:
    exam = _exam_picker("grade_exam")
    if not exam:
        return
    with st.expander("Questions in this exam"):
        for q in exam["questions"]:
            st.markdown(f"**{q['label']}** ({q['max_marks']:g} marks) — {escape(q['question'])}"
                        + ("  · _rubric set_" if q.get("rubric") else ""))

    with styled_card("🖊️ Answer sheet", "Answers must be labelled Q1, Q2 … (or Ans 1, Question 1)"):
        c1, c2 = st.columns([2, 1])
        name = c1.text_input("Student name", key="grade_name")
        roll = c2.text_input("Roll number (optional)", key="grade_roll")
        mode = st.radio("Answer sheet", ["Upload a scan or photo", "Paste the whole sheet", "Type each answer"],
                        horizontal=True, key="grade_mode")
        payload, upload, engine = {}, None, None
        if mode == "Upload a scan or photo":
            upload = st.file_uploader("PDF, image or .txt", type=["pdf", "png", "jpg", "jpeg", "webp", "tif", "tiff", "txt"],
                                      key="grade_file")
            engine = st.selectbox("Text recognition", list(OCR_LABELS), format_func=OCR_LABELS.get, key="grade_engine")
        elif mode == "Paste the whole sheet":
            payload["text"] = st.text_area("Answer sheet text", height=220, key="grade_text",
                                           placeholder="Q1. ...\nQ2. ...")
        else:
            payload["answers"] = {
                str(q["number"]): st.text_area(f"{q['label']}: {q['question'][:90]}", key=f"grade_ans_{q['number']}", height=90)
                for q in exam["questions"]
            }

        if st.button("🚀 Grade answer sheet", type="primary", use_container_width=True):
            if not name.strip():
                st.error("Enter the student's name.")
                return
            with st.spinner("Reading and grading every answer…"):
                try:
                    if upload is not None:
                        resp = api.post(
                            f"{BACKEND}/api/exams/{exam['id']}/submissions/file",
                            files={"file": (upload.name, upload.getvalue(), upload.type)},
                            data={"student_name": name, "roll_number": roll, "ocr_engine": engine},
                            timeout=900,
                        )
                    elif mode == "Upload a scan or photo":
                        st.error("Choose a file to upload.")
                        return
                    else:
                        payload.update(student_name=name, roll_number=roll or None)
                        if "answers" in payload:
                            payload["answers"] = {k: v for k, v in payload["answers"].items() if v.strip()}
                        resp = api.post(f"{BACKEND}/api/exams/{exam['id']}/submissions", json=payload, timeout=900)
                except requests.RequestException as exc:
                    st.error(f"Cannot reach the backend: {exc}")
                    return
            if resp.status_code != 200:
                st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
                return
            st.session_state["last_submission"] = resp.json()

    detail = st.session_state.get("last_submission")
    if detail and detail.get("exam", {}).get("id") == exam["id"]:
        render_submission(detail)


def render_submission(detail: dict) -> None:
    st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)
    student = detail.get("student") or {}
    st.markdown(f"### {escape(student.get('name', ''))}"
                + (f" · {escape(student['roll_number'])}" if student.get("roll_number") else ""))

    c1, c2, c3, c4 = st.columns(4)
    kpi_card(c1, "🎯", "Total", f"{detail['total_marks']:g}/{detail['max_total']:g}", "marks", "purple")
    kpi_card(c2, "📊", "Percentage", f"{detail['percentage']:.1f}%", f"grade {detail['grade']}", "blue")
    kpi_card(c3, "🔎", "Needs review", detail["needs_review_count"], "answers", "amber")
    kpi_card(c4, "∅", "Unanswered", detail["unanswered_count"], "questions", "rose")

    ocr = detail.get("ocr") or {}
    if ocr.get("engine"):
        engine = ocr["engine"] + (f" · {ocr['provider']} ({ocr['model']})" if ocr.get("provider") else "")
        st.caption(f"Text recognition: {engine}")
    for warning in ocr.get("warnings") or []:
        st.warning(warning)
    if detail.get("unmatched"):
        st.warning("These labelled answers did not match any question on the exam: "
                   + ", ".join(u["label"] for u in detail["unmatched"]))
    if detail.get("extracted_text"):
        with st.expander("Text read from the answer sheet"):
            st.text(detail["extracted_text"])

    st.dataframe(pd.DataFrame([{
        "Question": a["label"],
        "Marks": f"{a['marks']:g} / {a['max_marks']:g}",
        "Status": "Not answered" if a["status"] == "unanswered" else (
            "Teacher checked" if a.get("reviewed") else ("Needs review" if a.get("needs_review") else "AI graded")),
        "Confidence": f"{(a.get('confidence') or 0) * 100:.0f}%" if a["status"] == "graded" else "—",
    } for a in detail["answers"]]), hide_index=True, use_container_width=True)

    for answer in detail["answers"]:
        if answer["status"] != "graded":
            continue
        with st.expander(f"{answer['label']} · {answer['marks']:g}/{answer['max_marks']:g} marks"):
            if answer.get("needs_review"):
                st.info("Flagged for teacher review — see the Review Queue.")
            if answer.get("summary"):
                st.markdown(f'<div class="soft-callout">{escape(answer["summary"])}</div>', unsafe_allow_html=True)
            if any(c.get("evidence_spans") for c in answer.get("criteria") or []):
                render_highlighted_answer(answer.get("student_answer", ""), answer["criteria"])
            else:
                st.markdown(f'<div class="soft-callout" style="white-space:pre-wrap;">{escape(answer.get("student_answer", ""))}</div>',
                            unsafe_allow_html=True)
            left, right = st.columns(2)
            with left:
                render_tags("✅ Strengths", answer.get("strengths", []), "good")
            with right:
                render_tags("⚠️ Missing", answer.get("missing_concepts", []), "warn")

    try:
        pdf = api.get(f"{BACKEND}/api/submissions/{detail['id']}/report.pdf", timeout=60)
        if pdf.status_code == 200:
            st.download_button("📄 Download report card (PDF)", pdf.content,
                               file_name=f"report-card-{student.get('name', 'student').replace(' ', '_')}.pdf",
                               mime="application/pdf", use_container_width=True)
    except requests.RequestException:
        pass


# ─────────────────────────────────────────────
# Whole class (background job)
# ─────────────────────────────────────────────

def _sheets_from_csv(frame: pd.DataFrame) -> list:
    """CSV rows → sheets. Columns: student_name, roll_number, and text or Q1, Q2, …"""
    import re

    columns = {c.strip().lower(): c for c in frame.columns}
    name_col = next((columns[c] for c in ("student_name", "name", "student") if c in columns), None)
    if name_col is None:
        raise ValueError("The CSV needs a student_name column.")
    roll_col = next((columns[c] for c in ("roll_number", "roll", "roll_no") if c in columns), None)
    text_col = next((columns[c] for c in ("text", "answer_sheet", "sheet") if c in columns), None)
    question_cols = {re.sub(r"\D", "", c): columns[c] for c in columns if re.fullmatch(r"q\d+", c)}
    if text_col is None and not question_cols:
        raise ValueError("Add a 'text' column (whole labelled sheet) or columns Q1, Q2, ….")

    sheets = []
    for _, row in frame.fillna("").iterrows():
        name = str(row[name_col]).strip()
        if not name:
            continue
        sheet = {"student_name": name, "roll_number": str(row[roll_col]).strip() or None if roll_col else None}
        if text_col and str(row[text_col]).strip():
            sheet["text"] = str(row[text_col])
        else:
            sheet["answers"] = {n: str(row[c]) for n, c in question_cols.items() if str(row[c]).strip()}
        sheets.append(sheet)
    return sheets


def _render_class_grading() -> None:
    exam = _exam_picker("class_exam")
    if not exam:
        return
    with styled_card("👥 Grade a whole class", "Runs in the background — you can leave the page while it works"):
        mode = st.radio("Answer sheets", ["ZIP of scans, photos or .txt files", "CSV of typed answers"],
                        horizontal=True, key="class_mode")
        if mode.startswith("ZIP"):
            st.caption("One file per student. The file name gives the student: `R01_Asha_Rao.pdf` → roll R01, "
                       "Asha Rao; `Ravi Kumar.jpg` → Ravi Kumar. Up to 200 files.")
            upload = st.file_uploader("ZIP file", type=["zip"], key="class_zip")
            engine = st.selectbox("Text recognition", list(OCR_LABELS), format_func=OCR_LABELS.get, key="class_engine")
            if st.button("🚀 Start grading", type="primary", use_container_width=True, disabled=upload is None):
                start_job(f"/api/exams/{exam['id']}/jobs/sheets-zip", "class_job",
                          files={"file": (upload.name, upload.getvalue(), "application/zip")},
                          data={"ocr_engine": engine})
        else:
            st.caption("Columns: `student_name`, optional `roll_number`, then either `text` (the whole sheet "
                       "with Q1/Q2 labels) or one column per question: `Q1`, `Q2`, …")
            upload = st.file_uploader("CSV file", type=["csv"], key="class_csv")
            sheets = []
            if upload is not None:
                try:
                    sheets = _sheets_from_csv(pd.read_csv(upload))
                    st.success(f"{len(sheets)} answer sheets found.")
                except Exception as exc:
                    st.error(f"Could not read the CSV: {exc}")
            if st.button("🚀 Start grading", type="primary", use_container_width=True, disabled=not sheets):
                start_job(f"/api/exams/{exam['id']}/jobs/sheets", "class_job", json={"sheets": sheets})

    job_panel("class_job", _show_class_results)


def _show_class_results(job: dict) -> None:
    result = job.get("result") or {}
    graded, failed = result.get("graded", []), result.get("failed", [])
    st.success(f"Graded {len(graded)} answer sheet(s)." + (f" {len(failed)} could not be graded." if failed else ""))
    if graded:
        st.dataframe(pd.DataFrame([{
            "Student": g["student_name"], "Roll no.": g.get("roll_number") or "",
            "Marks": f"{g['total_marks']:g} / {g['max_total']:g}", "%": g["percentage"], "Grade": g["grade"],
            "Needs review": g["needs_review"] or "", "Unanswered": g["unanswered"] or "",
        } for g in graded]), hide_index=True, use_container_width=True)
        st.caption("Open Class Insights for the gradebook, heatmaps, report cards and the copy check.")
    for item in failed:
        st.warning(f"{item.get('filename') or item['student_name']}: {item['error']}")


# ─────────────────────────────────────────────
# Manage
# ─────────────────────────────────────────────

def _render_manage() -> None:
    exam = _exam_picker("manage_exam")
    if not exam:
        return
    st.caption(f"Collection: {exam.get('collection') or 'default'} · created {exam.get('created_at', '')[:16].replace('T', ' ')}")
    for q in exam["questions"]:
        with st.expander(f"{q['label']} · {q['max_marks']:g} marks · {q['question'][:70]}"):
            st.markdown(f"**Model answer:** {escape(q['model_answer'])}")
            rubric = st.text_area("Rubric", value=q.get("rubric") or "", key=f"edit_rubric_{q['id']}", height=120)
            if st.button("Save rubric", key=f"save_rubric_{q['id']}"):
                resp = api.patch(f"{BACKEND}/api/exams/{exam['id']}/questions/{q['number']}",
                                      json={"rubric": rubric}, timeout=15)
                if resp.status_code == 200:
                    st.success("Saved. It applies to answer sheets graded from now on.")
                else:
                    st.error(error_detail(resp))

    with st.expander("⚠️ Delete this exam"):
        st.warning("Deletes the exam, its questions, every graded answer sheet and their evaluations. This cannot be undone.")
        if st.checkbox(f"Yes, delete '{exam['title']}'", key=f"confirm_delete_{exam['id']}"):
            if st.button("Delete exam", type="secondary"):
                resp = api.delete(f"{BACKEND}/api/exams/{exam['id']}", timeout=30)
                if resp.status_code == 200:
                    st.success("Exam deleted.")
                    st.rerun()
                else:
                    st.error(error_detail(resp))


def _get(path: str, default):
    try:
        resp = api.get(f"{BACKEND}{path}", timeout=15)
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return default
