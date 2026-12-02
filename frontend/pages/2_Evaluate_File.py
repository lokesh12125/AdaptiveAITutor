"""
frontend/pages/2_Evaluate_File.py
---------------------------------
File-based evaluation with OCR preview, confidence, and editable text.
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
    render_file_row,
    muted_label,
)

from frontend.api import BACKEND, collection_selector, error_detail
from frontend.api import api


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Document Evaluation</div>
            <h1 style="font-size: 1.8rem;">📄 Evaluate File / Image</h1>
            <p>Upload a student answer sheet (PDF, PNG, JPG) — our OCR pipeline extracts text and evaluates it automatically.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with styled_card("📤 Upload & Configure", "Upload a student answer file and provide reference details"):
        uploaded_file = st.file_uploader(
            "Student Answer File",
            type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
            help="Supported: PDF, PNG, JPG, TIFF, BMP, WebP",
        )

        if uploaded_file:
            render_file_row(uploaded_file.name, uploaded_file.size)

            # Format badges
            ext = uploaded_file.name.rsplit(".", 1)[-1].upper() if "." in uploaded_file.name else "?"
            st.markdown(
                f"""<div style="margin:8px 0;">
                    <span class="tag info">📎 {ext}</span>
                    <span class="tag">📏 {uploaded_file.size / 1024:.1f} KB</span>
                </div>""",
                unsafe_allow_html=True,
            )

        question = st.text_area(
            "Question",
            placeholder="What question is the student answering?",
            height=80,
        )

        model_answer = st.text_area(
            "Reference / Model Answer",
            placeholder="The ideal answer for comparison...",
            height=140,
        )

        with st.expander("📏 Optional: Rubric Criteria"):
            rubric = st.text_area(
                "Rubric (optional)",
                placeholder="Criterion and weights...",
                height=100,
                key="file_rubric",
            )

        collection = collection_selector("📚 Reference collection", key="file_collection")

        inputs_ready = all([
            uploaded_file,
            question and question.strip(),
            model_answer and model_answer.strip(),
        ])

        evaluate_clicked = st.button(
            "🚀 Extract & Evaluate",
            disabled=not inputs_ready,
            use_container_width=True,
        )

    if evaluate_clicked and inputs_ready:
        st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

        with st.status("🤖 Processing Document...", expanded=True) as status:
            st.write("📄 Extracting text with OCR pipeline...")
            start = time.time()

            try:
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                data = {
                    "question": question.strip(),
                    "model_answer": model_answer.strip(),
                    "split_questions": "true",
                    "collection": collection,
                }
                if rubric and rubric.strip():
                    data["rubric"] = rubric.strip()

                resp = api.post(f"{BACKEND}/evaluate/file", files=files, data=data, timeout=180)
                elapsed = time.time() - start

                if resp.status_code != 200:
                    status.update(label="❌ Processing Failed", state="error")
                    st.error(f"API Error ({resp.status_code}): {error_detail(resp)}")
                    return

                result = resp.json()
                st.write("✅ OCR extraction complete.")
                st.write("📏 Running evaluation...")
                status.update(label="✅ Complete!", state="complete")

            except requests.ConnectionError:
                status.update(label="❌ Connection Error", state="error")
                st.error("Cannot connect to backend.")
                return
            except Exception as e:
                status.update(label="❌ Error", state="error")
                st.error(f"Error: {e}")
                return

        # ── OCR Results ──────────────────────
        with styled_card("📄 OCR Extraction", f'{result.get("page_count", 0)} page(s) processed'):
            ocr_text = result.get("text", "")

            muted_label("EXTRACTED TEXT")
            st.text_area(
                "Extracted Text (editable for correction)",
                value=ocr_text,
                height=200,
                key="ocr_preview",
                disabled=True,
            )

            # OCR stats
            c1, c2, c3 = st.columns(3)
            c1.metric("Pages", result.get("page_count", 0))
            c2.metric("Characters", len(ocr_text))
            c3.metric("Mode", result.get("mode", "full_text"))

        # ── Evaluation Results ───────────────
        if result.get("mode") == "question_split":
            evaluations = result.get("evaluations", [])
            st.markdown(f"#### 📝 {len(evaluations)} Question(s) Detected")
            for i, eval_item in enumerate(evaluations):
                q_id = eval_item.get("question_id", f"Q{i+1}")
                answer = eval_item.get("answer", "")
                evaluation = eval_item.get("evaluation", {})

                with st.expander(f"📝 {q_id}: {answer[:80]}...", expanded=i == 0):
                    render_evaluation_result(evaluation, elapsed=elapsed, compact=True)
        else:
            evaluation = result.get("evaluation", {})
            render_evaluation_result(evaluation, elapsed=elapsed)
