import streamlit as st
import pandas as pd
from frontend.utils import extract_uploaded_text_and_pages, safe_evaluate_answer
from frontend.components.ui import card_open, card_close, muted_label, render_evaluation_result, metric_card, truncate

import os

left_hero, right_hero = st.columns([2.5, 1], gap="large")

with left_hero:
    st.markdown("<h1 style='margin-bottom: 0;'>Evaluate File</h1>", unsafe_allow_html=True)
    st.markdown(
        """
        <p style='color: var(--subtext); font-size: 1.05rem; margin-top: 10px; line-height: 1.6;'>
            Upload scanned documents, handwritten exams, or PDFs to process them automatically.
            <br><br>
            <strong>How it works:</strong>
            <ul style='color: var(--subtext); font-size: 0.95rem; margin-top: 4px;'>
                <li>Our advanced OCR pipeline extracts text from your files.</li>
                <li>Preview the extracted text and verify OCR accuracy.</li>
                <li>Evaluate the extracted content instantly against your rubric.</li>
            </ul>
        </p>
        """, 
        unsafe_allow_html=True
    )

with right_hero:
    image_path = os.path.join(os.path.dirname(__file__), "..", "assets", "file_eval.png")
    if os.path.exists(image_path):
        st.image(image_path, use_container_width=True)

def render_ocr_preview(full_text: str, pages: list, answers: list) -> None:
    card_open("🔍 OCR Preview", "Extracted answer text and detected question splits.")
    page_count = len(pages) if pages else 1
    metric_card(st.columns(1)[0], "Pages", page_count, "Extracted from upload")
    st.text_area("Extracted text", value=full_text, height=160, disabled=True)
    if answers:
        preview_rows = [
            {
                "Question": answer.get("question_id") if isinstance(answer, dict) else answer.question_id,
                "Pages": ", ".join(map(str, sorted(answer.get("source_pages") if isinstance(answer, dict) else answer.source_pages))),
                "Preview": truncate(answer.get("answer") if isinstance(answer, dict) else answer.answer, 150),
            }
            for answer in answers
        ]
        st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True)
    card_close()

card_open("📄 File Evaluation", "Upload a PDF or image, extract OCR text, then evaluate detected answers.")
left, right = st.columns([0.9, 1.1], gap="large")
with left:
    muted_label("📎 Student Answer File")
    uploaded_file = st.file_uploader(
        "Student answer file",
        type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp", "txt", "csv"],
        label_visibility="collapsed",
    )
    split_questions = st.toggle("Split Q1/Q2 answers", value=True)
with right:
    muted_label("📘 Question")
    question = st.text_area("Question", height=120, label_visibility="collapsed")
    muted_label("🧠 Model Answer")
    model_answer = st.text_area("Model answer", height=140, label_visibility="collapsed")
    muted_label("📏 Rubric")
    rubric = st.text_area("Rubric", height=120, label_visibility="collapsed")
run = st.button("🚀 OCR & Evaluate File", type="primary", use_container_width=True)
card_close()

if run:
    if uploaded_file is None:
        st.error("Upload a file first.")
    elif not question.strip() or not model_answer.strip():
        st.error("Question and model answer are required.")
    else:
        with st.spinner("Extracting answer text..."):
            try:
                ocr_result = extract_uploaded_text_and_pages(uploaded_file)
                full_text = ocr_result["text"]
                pages = ocr_result["pages"]
                detected_answers = ocr_result["questions"] if split_questions else []
            except Exception as exc:
                st.error(str(exc))
                st.stop()

        render_ocr_preview(full_text, pages, detected_answers)

        if detected_answers:
            for answer in detected_answers:
                q_id = answer.get("question_id") if isinstance(answer, dict) else answer.question_id
                src_pages = answer.get("source_pages") if isinstance(answer, dict) else answer.source_pages
                ans_text = answer.get("answer") if isinstance(answer, dict) else answer.answer
                
                st.markdown(f"#### {q_id} · pages {', '.join(map(str, sorted(src_pages)))}")
                result = safe_evaluate_answer(
                    question=question,
                    model_answer=model_answer,
                    student_answer=ans_text,
                    rubric=rubric,
                    api_key=st.session_state.get("api_key"),
                )
                render_evaluation_result(result, compact=True)
        else:
            result = safe_evaluate_answer(
                question=question,
                model_answer=model_answer,
                student_answer=full_text,
                rubric=rubric,
                api_key=st.session_state.get("api_key"),
            )
            render_evaluation_result(result, compact=True)
