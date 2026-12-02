"""
frontend/pages/1_Evaluate_Text.py
---------------------------------
Enhanced text evaluation page with pipeline animation and comprehensive results.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)


import time

import requests
import streamlit as st

from frontend.components.ui import (
    styled_card,
    render_evaluation_result,
)

from frontend.api import BACKEND, collection_selector, error_detail
from frontend.api import api


def _draft_rubric() -> None:
    """Fill the rubric box with a draft generated from the question and model answer."""
    question = st.session_state.get("eval_question", "")
    answer = st.session_state.get("eval_model_answer", "")
    if len(question.strip()) < 3 or len(answer.strip()) < 3:
        st.session_state["rubric_note"] = ("warning", "Enter the question and model answer first.")
        return
    try:
        resp = api.post(f"{BACKEND}/api/rubrics/generate",
                             json={"question": question, "model_answer": answer, "max_marks": 10}, timeout=120)
    except requests.RequestException as exc:
        st.session_state["rubric_note"] = ("error", f"Cannot reach the backend: {exc}")
        return
    if resp.status_code != 200:
        st.session_state["rubric_note"] = ("error", error_detail(resp))
        return
    body = resp.json()
    st.session_state["eval_rubric"] = body["rubric_text"]
    st.session_state["rubric_note"] = ("info", f"Draft by {body['method']}. Edit before grading."
                                       + (" " + " ".join(body["warnings"]) if body.get("warnings") else ""))


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">AI-Powered Evaluation</div>
            <h1 style="font-size: 1.8rem;">✍️ Evaluate Text Answer</h1>
            <p>Enter a question, reference answer, and student response to get instant AI-powered evaluation with explainable scores.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with styled_card("📝 Input", "Provide the evaluation inputs below"):
        question = st.text_area(
            "Question",
            placeholder="e.g., What is photosynthesis?",
            height=80,
            key="eval_question",
        )

        left, right = st.columns(2)
        with left:
            model_answer = st.text_area(
                "Reference / Model Answer",
                placeholder="The ideal answer the student should match...",
                height=160,
                key="eval_model_answer",
            )

        with right:
            student_answer = st.text_area(
                "Student Answer",
                placeholder="The student's submitted answer...",
                height=160,
                key="eval_student_answer",
            )

        with st.expander("📏 Optional: Rubric Criteria"):
            rubric = st.text_area(
                "Rubric (optional)",
                placeholder="e.g., Accuracy: 30%\nCompleteness: 30%\nClarity: 20%\nTechnical Depth: 20%",
                height=100,
                key="eval_rubric",
            )
            st.button("✨ Draft rubric from model answer", on_click=_draft_rubric)
            note = st.session_state.get("rubric_note")
            if note:
                getattr(st, note[0])(note[1])

        collection = collection_selector("📚 Reference collection", key="eval_collection")

        # Input validation feedback
        inputs_ready = all([
            question and question.strip(),
            model_answer and model_answer.strip(),
            student_answer and student_answer.strip(),
        ])

        if not inputs_ready:
            missing = []
            if not (question and question.strip()):
                missing.append("Question")
            if not (model_answer and model_answer.strip()):
                missing.append("Model Answer")
            if not (student_answer and student_answer.strip()):
                missing.append("Student Answer")
            st.markdown(
                f'<div style="font-size:0.82rem; color:var(--subtext); padding:4px 0;">Fill in: {", ".join(missing)}</div>',
                unsafe_allow_html=True,
            )

        evaluate_clicked = st.button(
            "🚀 Evaluate Answer",
            disabled=not inputs_ready,
            use_container_width=True,
        )

    if evaluate_clicked and inputs_ready:
        st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

        with st.status("🤖 AI Evaluation Pipeline Running...", expanded=True) as status:
            st.write("Running the evaluation pipeline (the full step trace appears below)...")

            start = time.time()
            try:
                payload = {
                    "question": question.strip(),
                    "model_answer": model_answer.strip(),
                    "student_answer": student_answer.strip(),
                    "collection": collection,
                }
                if rubric and rubric.strip():
                    payload["rubric"] = rubric.strip()

                resp = api.post(f"{BACKEND}/evaluate", json=payload, timeout=120)
                elapsed = time.time() - start

                if resp.status_code == 200:
                    result = resp.json()
                    status.update(label="✅ Evaluation Complete!", state="complete")
                else:
                    status.update(label="❌ Evaluation Failed", state="error")
                    st.error(f"API Error ({resp.status_code}): {error_detail(resp)}")
                    return

            except requests.ConnectionError:
                status.update(label="❌ Connection Error", state="error")
                st.error("Cannot connect to the backend. Make sure `uvicorn app.main:app` is running.")
                return
            except Exception as e:
                status.update(label="❌ Error", state="error")
                st.error(f"Error: {e}")
                return

        # Render the full evaluation result
        render_evaluation_result(result, elapsed=elapsed)

        if result.get("evaluation_id"):
            try:
                pdf = api.get(f"{BACKEND}/api/evaluations/{result['evaluation_id']}/report.pdf", timeout=60)
                if pdf.status_code == 200:
                    st.download_button("📄 Download PDF report", pdf.content,
                                       file_name="evaluation-report.pdf", mime="application/pdf",
                                       use_container_width=True)
            except requests.RequestException:
                pass
