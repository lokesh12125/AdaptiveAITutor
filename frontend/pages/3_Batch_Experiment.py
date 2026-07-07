import streamlit as st
import pandas as pd
from pathlib import Path
from frontend.utils import extract_uploaded_text_and_pages, safe_evaluate_answer
from frontend.components.ui import card_open, card_close, muted_label, render_file_row, metric_card

import os

left_hero, right_hero = st.columns([2.5, 1], gap="large")

with left_hero:
    st.markdown("<h1 style='margin-bottom: 0;'>Batch Experiment</h1>", unsafe_allow_html=True)
    st.markdown(
        """
        <p style='color: var(--subtext); font-size: 1.05rem; margin-top: 10px; line-height: 1.6;'>
            Scale your evaluation seamlessly. Grade hundreds of answers in a single run.
            <br><br>
            <strong>Supported Formats:</strong>
            <ul style='color: var(--subtext); font-size: 0.95rem; margin-top: 4px;'>
                <li><strong>CSV Dataset:</strong> Upload a file with 'Question', 'Model Answer', 'Student Answer', and 'Rubric' columns.</li>
                <li><strong>Multiple Files:</strong> Upload multiple PDFs/images. (Requires setting global parameters below).</li>
            </ul>
        </p>
        """, 
        unsafe_allow_html=True
    )

with right_hero:
    image_path = os.path.join(os.path.dirname(__file__), "..", "assets", "batch_eval.png")
    if os.path.exists(image_path):
        st.image(image_path, use_container_width=True)

def build_batch_error_row(file_name: str, message: str) -> dict[str, object]:
    return {
        "File Name": file_name,
        "Score": None,
        "Status": "Failed",
        "Feedback": message,
    }

def evaluate_batch_text(
    file_name: str,
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: str,
) -> dict[str, object]:
    if not student_answer.strip():
        return build_batch_error_row(file_name, "No text extracted from file.")

    result = safe_evaluate_answer(
        question=question,
        model_answer=model_answer,
        student_answer=student_answer,
        rubric=rubric,
        api_key=st.session_state.get("api_key"),
    )
    if "error" in result:
        return build_batch_error_row(file_name, result["error"])

    scores = result["scores"]
    feedback = result["feedback"]
    return {
        "File Name": file_name,
        "Score": scores.get("final_score"),
        "Status": "Completed",
        "Feedback": feedback.get("summary", ""),
    }

def evaluate_uploaded_file_for_batch(
    uploaded_file,
    question: str,
    model_answer: str,
    rubric: str,
    csv_mode: str,
) -> list[dict[str, object]]:
    suffix = Path(uploaded_file.name).suffix.lower()

    if suffix == ".csv" and csv_mode == "Evaluate each row separately":
        try:
            csv_df = pd.read_csv(uploaded_file)
        except Exception as exc:
            return [build_batch_error_row(uploaded_file.name, f"Could not read CSV: {exc}")]

        rows = []
        for row_index, row in csv_df.iterrows():
            student_answer = " | ".join(f"{col}: {row[col]}" for col in csv_df.columns)
            rows.append(
                evaluate_batch_text(
                    file_name=f"{uploaded_file.name} · row {row_index + 1}",
                    question=question,
                    model_answer=model_answer,
                    student_answer=student_answer,
                    rubric=rubric,
                )
            )
        return rows

    try:
        student_answer, _pages = extract_uploaded_text_and_pages(uploaded_file)
    except Exception as exc:
        return [build_batch_error_row(uploaded_file.name, str(exc))]

    return [
        evaluate_batch_text(
            file_name=uploaded_file.name,
            question=question,
            model_answer=model_answer,
            student_answer=student_answer,
            rubric=rubric,
        )
    ]

def run_uploaded_batch(
    uploaded_files: list,
    question: str,
    model_answer: str,
    rubric: str,
    csv_mode: str,
    progress_slot,
    status_slot,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    total = len(uploaded_files)
    progress = progress_slot.progress(0)

    for index, uploaded_file in enumerate(uploaded_files, start=1):
        status_slot.markdown(f'<span class="status-pill">Processing {uploaded_file.name}</span>', unsafe_allow_html=True)
        file_rows = evaluate_uploaded_file_for_batch(
            uploaded_file=uploaded_file,
            question=question,
            model_answer=model_answer,
            rubric=rubric,
            csv_mode=csv_mode,
        )
        rows.extend(file_rows)
        progress.progress(index / total)

    status_slot.success(f"Batch complete. Processed {len(rows)} result rows from {total} files.")
    return rows

def render_batch_summary(results: list[dict[str, object]], total_files: int) -> None:
    numeric_scores = [
        float(row["Score"])
        for row in results
        if row.get("Score") is not None and pd.notna(row.get("Score"))
    ]
    average = sum(numeric_scores) / len(numeric_scores) if numeric_scores else 0.0
    highest = max(numeric_scores) if numeric_scores else 0.0
    lowest = min(numeric_scores) if numeric_scores else 0.0

    cols = st.columns(4)
    metric_card(cols[0], "Average Score", f"{average:.2f}", "Mean score")
    metric_card(cols[1], "Highest Score", f"{highest:.2f}", "Top result")
    metric_card(cols[2], "Lowest Score", f"{lowest:.2f}", "Lowest result")
    metric_card(cols[3], "Total Files", str(total_files), "Result rows")

st.markdown(
    """
    <div class="card">
        <div class="card-title">📦 Professional Batch Experiment</div>
        <div class="card-subtitle">Upload multiple answer files, run evaluation with progress tracking, review results, and export CSV.</div>
    </div>
    """,
    unsafe_allow_html=True,
)

card_open("📤 Upload Files", "Accepts PDF, PNG, JPG, TXT, and CSV files.")
uploaded_files = st.file_uploader(
    "Batch answer files",
    type=["pdf", "png", "jpg", "jpeg", "txt", "csv"],
    accept_multiple_files=True,
    label_visibility="collapsed",
)
card_close()

card_open("📋 Uploaded Files List", "Review files before running the batch.")
if uploaded_files:
    for uploaded_file in uploaded_files:
        render_file_row(uploaded_file.name, uploaded_file.size)
else:
    st.markdown('<div class="soft-callout">No files uploaded yet.</div>', unsafe_allow_html=True)
card_close()

card_open("⚙️ Batch Evaluation Inputs", "These references are applied to every uploaded answer file.")
left, right = st.columns([1, 1], gap="large")
with left:
    muted_label("📘 Question")
    question = st.text_area("Batch question", height=130, label_visibility="collapsed")
    muted_label("🧠 Model Answer")
    model_answer = st.text_area("Batch model answer", height=150, label_visibility="collapsed")
with right:
    muted_label("📏 Rubric")
    rubric = st.text_area("Batch rubric", height=150, label_visibility="collapsed")
    muted_label("🧾 CSV Handling")
    csv_mode = st.selectbox(
        "CSV handling",
        ["Evaluate entire CSV as one answer", "Evaluate each row separately"],
        label_visibility="collapsed",
    )
card_close()

card_open("🚀 Action Button", "Start the multi-file evaluation run.")
run_batch = st.button("🚀 Run Batch Evaluation", type="primary", use_container_width=True)
progress_slot = st.empty()
status_slot = st.empty()
card_close()

if run_batch:
    if not uploaded_files:
        st.error("Upload at least one file.")
    elif not question.strip() or not model_answer.strip():
        st.error("Question and model answer are required.")
    else:
        results = run_uploaded_batch(
            uploaded_files=uploaded_files,
            question=question,
            model_answer=model_answer,
            rubric=rubric,
            csv_mode=csv_mode,
            progress_slot=progress_slot,
            status_slot=status_slot,
        )
        st.session_state["batch_results"] = results
        st.session_state["batch_total_files"] = len(uploaded_files)

results = st.session_state.get("batch_results", [])
total_files = st.session_state.get("batch_total_files", len(uploaded_files or []))

card_open("📊 Results Table", "Clean evaluation table for every processed file.")
if results:
    results_df = pd.DataFrame(results)
    st.dataframe(results_df, use_container_width=True, hide_index=True)
    st.download_button(
        "Download Results CSV",
        data=results_df.to_csv(index=False).encode("utf-8"),
        file_name="explaingrade_batch_results.csv",
        mime="text/csv",
        use_container_width=True,
    )
else:
    st.markdown('<div class="soft-callout">Run batch evaluation to populate results.</div>', unsafe_allow_html=True)
card_close()

card_open("📈 Summary Statistics", "Aggregate performance across the batch.")
render_batch_summary(results, total_files)
card_close()
