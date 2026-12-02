"""
frontend/pages/10_Class_Insights.py
-----------------------------------
Class-level views of an exam: gradebook and report cards, a student × question
and student × rubric-criterion mastery heatmap, and the copy check.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)

from html import escape

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from frontend.api import BACKEND, error_detail
from frontend.api import api
from frontend.components.ui import kpi_card, styled_card

# Red → amber → green, used for mastery percentages.
_MASTERY_SCALE = [[0.0, "#FEE2E2"], [0.4, "#FDE68A"], [0.7, "#BBF7D0"], [1.0, "#15803D"]]


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Class Insights</div>
            <h1 style="font-size: 1.8rem;">🏫 Gradebook & Class Analytics</h1>
            <p>See how the whole class did, which ideas they are missing, export marks and report cards,
            and check for answers that look copied.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    exams = _get("/api/exams", {}).get("exams", [])
    if not exams:
        st.info("No exams yet. Create one on the Exams page.")
        return
    labels = {e["id"]: f"{e['title']} · {e['submission_count']} answer sheets" for e in exams}
    exam_id = st.selectbox("Exam", list(labels), format_func=labels.get, key="insights_exam")

    gradebook_tab, analytics_tab, copy_tab = st.tabs(["📒 Gradebook", "🗺️ Class analytics", "🧬 Copy check"])
    with gradebook_tab:
        _render_gradebook(exam_id)
    with analytics_tab:
        _render_analytics(exam_id)
    with copy_tab:
        _render_copy_check(exam_id)


def _render_gradebook(exam_id: str) -> None:
    submissions = _get(f"/api/exams/{exam_id}/submissions", {}).get("submissions", [])
    if not submissions:
        st.info("No graded answer sheets for this exam yet.")
        return
    rows = []
    for s in submissions:
        row = {"Student": s["student"]["name"], "Roll no.": s["student"].get("roll_number") or ""}
        for a in s["answers"]:
            row[f"{a['label']} (/{a['max_marks']:g})"] = a["marks"] if a["status"] == "graded" else None
        row.update({
            f"Total (/{s['max_total']:g})": s["total_marks"],
            "%": s["percentage"],
            "Grade": s["grade"],
            "Needs review": s["needs_review_count"] or "",
        })
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption("Marks use the teacher's score wherever an answer has been reviewed. Empty cells were not answered.")

    c1, c2 = st.columns(2)
    csv_resp = _get_raw(f"/api/exams/{exam_id}/gradebook.csv")
    if csv_resp is not None:
        c1.download_button("📥 Gradebook (CSV)", csv_resp.content, file_name="gradebook.csv",
                           mime="text/csv", use_container_width=True)
    if c2.button("🗜️ Prepare all report cards (ZIP)", use_container_width=True):
        zip_resp = _get_raw(f"/api/exams/{exam_id}/report-cards.zip", timeout=300)
        if zip_resp is not None:
            st.session_state["report_zip"] = (exam_id, zip_resp.content)
    prepared = st.session_state.get("report_zip")
    if prepared and prepared[0] == exam_id:
        st.download_button("⬇️ Download report cards (ZIP)", prepared[1], file_name="report-cards.zip",
                           mime="application/zip", use_container_width=True)

    with styled_card("📄 One report card", "Download a single student's PDF"):
        names = {s["id"]: f"{s['student']['name']} · {s['percentage']:.1f}%" for s in submissions}
        chosen = st.selectbox("Student", list(names), format_func=names.get, key="report_student")
        pdf = _get_raw(f"/api/submissions/{chosen}/report.pdf")
        if pdf is not None:
            st.download_button("Download PDF", pdf.content, file_name="report-card.pdf",
                               mime="application/pdf", key="one_report")


def _render_analytics(exam_id: str) -> None:
    data = _get(f"/api/exams/{exam_id}/analytics", None)
    if not data or not data.get("students"):
        st.info("Analytics appear once answer sheets have been graded.")
        return
    summary = data["summary"]
    c1, c2, c3, c4, c5 = st.columns(5)
    kpi_card(c1, "👩‍🎓", "Students", summary["students"], "graded", "purple")
    kpi_card(c2, "📊", "Average", f"{summary['average_percentage']:.1f}%", f"median {summary['median_percentage']:.1f}%", "blue")
    kpi_card(c3, "✅", "Pass rate", f"{summary['pass_rate']:.0f}%", f"pass mark {summary['pass_mark_percent']:g}%", "green")
    kpi_card(c4, "📈", "Range", f"{summary['lowest_percentage']:.0f}–{summary['highest_percentage']:.0f}%", "lowest–highest", "cyan")
    kpi_card(c5, "🔎", "To review", summary["answers_needing_review"], "answers", "amber")

    st.markdown("#### Mastery by question")
    _heatmap(data["question_matrix"], [q["label"] for q in data["questions"]], data["students"])

    if data.get("criteria_columns"):
        st.markdown("#### Mastery by rubric criterion")
        st.caption("Each column is one criterion of one question's rubric. Gaps mean the criterion was not assessed for that student.")
        columns = [f"{c['question']} · {c['criterion'][:28]}" for c in data["criteria_columns"]]
        _heatmap(data["criteria_matrix"], columns, data["students"])

    left, right = st.columns(2)
    with left:
        with styled_card("📉 Weakest criteria", "Lowest class average — candidates for re-teaching"):
            if data["weakest_criteria"]:
                st.dataframe(pd.DataFrame([{
                    "Question": c["question"], "Criterion": c["criterion"],
                    "Class average": f"{c['average']:.0f}%", "Students": c["students"],
                } for c in data["weakest_criteria"]]), hide_index=True, use_container_width=True)
            else:
                st.caption("Needs LLM grading with rubric criteria.")
    with right:
        with styled_card("🧩 Most-missed concepts", "Concepts the grader found missing most often"):
            if data["missed_concepts"]:
                st.dataframe(pd.DataFrame([{
                    "Concept": c["concept"], "Students": c["count"],
                    "Who": ", ".join(sorted(set(c["students"])))[:80],
                } for c in data["missed_concepts"]]), hide_index=True, use_container_width=True)
            else:
                st.caption("No missing concepts recorded.")

    averages = data["question_averages"]
    fig = go.Figure(go.Bar(x=[q["label"] for q in averages], y=[q["average"] for q in averages],
                           marker_color="#8B5CF6", text=[f"{q['average']:.0f}%" for q in averages],
                           textposition="outside"))
    fig.update_layout(height=260, margin=dict(l=20, r=20, t=30, b=20), yaxis=dict(range=[0, 105], title="Class average %"),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", title="Average by question")
    st.plotly_chart(fig, use_container_width=True)


def _heatmap(matrix: list, columns: list, students: list) -> None:
    fig = go.Figure(go.Heatmap(
        z=matrix, x=columns, y=students, zmin=0, zmax=100, colorscale=_MASTERY_SCALE,
        text=[[("" if v is None else f"{v:.0f}") for v in row] for row in matrix],
        texttemplate="%{text}", hovertemplate="%{y} · %{x}: %{z:.0f}%<extra></extra>",
        colorbar=dict(title="%"),
    ))
    fig.update_layout(height=max(220, 40 * len(students) + 120), margin=dict(l=20, r=20, t=20, b=20),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      xaxis=dict(side="top"), yaxis=dict(autorange="reversed"))
    # The toolbar would cover the top-side column labels.
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def _render_copy_check(exam_id: str) -> None:
    data = _get(f"/api/exams/{exam_id}/copy-check", None)
    if not data:
        st.error("Could not run the copy check.")
        return
    t = data["thresholds"]
    st.caption(
        f"Compares every pair of students' answers to the same question. A pair is flagged when "
        f"{t['phrase_overlap'] * 100:.0f}%+ of their three-word phrases match (phrases from the model answer "
        f"don't count), or when the answers are near-identical in meaning and share phrases. "
        f"Answers under {t['min_words']} words are skipped. A flag is a prompt to look, not proof of copying."
    )
    if not data["flags"]:
        st.success(f"No suspicious pairs among {data['students']} answer sheets.")
        return
    st.warning(f"{data['pairs_flagged']} pair(s) flagged.")
    for flag in data["flags"]:
        with st.expander(f"{flag['question']}: {flag['student_a']} ↔ {flag['student_b']} · "
                         f"{flag['phrase_overlap'] * 100:.0f}% shared phrases"):
            st.markdown(f"Phrase overlap **{flag['phrase_overlap'] * 100:.0f}%** · meaning similarity "
                        f"**{flag['cosine'] * 100:.0f}%**")
            for phrase in flag["shared_phrases"]:
                st.markdown(f'<div class="soft-callout" style="margin-bottom:6px;">“{escape(phrase)}”</div>',
                            unsafe_allow_html=True)


def _get(path: str, default):
    try:
        resp = api.get(f"{BACKEND}{path}", timeout=60)
        if resp.status_code == 200:
            return resp.json()
        if default is None:
            st.error(error_detail(resp))
    except requests.RequestException as exc:
        st.error(f"Cannot reach the backend: {exc}")
    return default


def _get_raw(path: str, timeout: int = 60):
    try:
        resp = api.get(f"{BACKEND}{path}", timeout=timeout)
        if resp.status_code == 200:
            return resp
        st.error(error_detail(resp))
    except requests.RequestException as exc:
        st.error(f"Cannot reach the backend: {exc}")
    return None
