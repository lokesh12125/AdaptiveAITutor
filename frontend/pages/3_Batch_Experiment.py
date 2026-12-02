"""
frontend/pages/3_Batch_Experiment.py
------------------------------------
Batch evaluation with progress tracking, analytics, and export.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)


import json

import streamlit as st
import pandas as pd

from frontend.components.ui import (
    styled_card,
    kpi_card,
    render_evaluation_result,
)

from frontend.api import BACKEND
from frontend.api import api
from frontend.components.jobs import job_panel, start_job


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Batch Processing</div>
            <h1 style="font-size: 1.8rem;">📦 Batch Experiment</h1>
            <p>Evaluate the built-in dataset or upload custom records for batch evaluation with analytics and visualization.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab1, tab2 = st.tabs(["📊 Built-in Dataset", "📤 Custom Upload"])

    with tab1:
        _render_builtin_dataset()

    with tab2:
        _render_custom_upload()

    job_panel("batch_job", _show_job_results)


def _render_builtin_dataset() -> None:
    """Evaluate the built-in sample dataset."""
    with styled_card("📊 Sample Dataset", "15 curated QA pairs across multiple subjects"):
        try:
            resp = api.get(f"{BACKEND}/dataset", timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                records = data.get("records", [])
                st.markdown(f'<span class="status-pill">{len(records)} records available</span>', unsafe_allow_html=True)

                df = pd.DataFrame(records)
                display_cols = [c for c in ["id", "question", "score"] if c in df.columns]
                if display_cols:
                    df_display = df[display_cols].copy()
                    if "question" in df_display.columns:
                        df_display["question"] = df_display["question"].str[:60] + "..."
                    st.dataframe(df_display, use_container_width=True, hide_index=True)
            else:
                st.warning("Could not load dataset.")
                return
        except Exception:
            st.error("Cannot connect to backend.")
            return

        max_records = st.slider("Max records to evaluate", 1, min(15, len(records)), 5)
        run_clicked = st.button("🚀 Run Batch Evaluation", key="run_builtin", use_container_width=True)

    if run_clicked:
        _run_batch_evaluation(max_records)


def _render_custom_upload() -> None:
    """Upload and evaluate a custom JSON file."""
    with styled_card("📤 Upload Custom Dataset", "Upload a JSON file with question/answer pairs"):
        st.markdown(
            """
            <div class="soft-callout">
                <b>Expected JSON format:</b><br>
                <code>[{"question": "...", "model_answer": "...", "student_answer": "...", "score": 7.5}, ...]</code>
            </div>
            """,
            unsafe_allow_html=True,
        )

        uploaded = st.file_uploader("Upload JSON", type=["json"], key="batch_upload")
        if uploaded:
            try:
                records = json.loads(uploaded.read())
                st.success(f"Loaded {len(records)} records from {uploaded.name}")

                max_records = st.slider("Max records", 1, min(20, len(records)), min(5, len(records)), key="custom_max")
                run_custom = st.button("🚀 Evaluate Custom Dataset", key="run_custom", use_container_width=True)

                if run_custom:
                    _run_custom_batch(records[:max_records])
            except Exception as e:
                st.error(f"Invalid JSON: {e}")


def _run_batch_evaluation(max_records: int) -> None:
    """Grade the built-in dataset as a background job."""
    start_job("/api/jobs/dataset", "batch_job", json={"max_records": max_records})


def _run_custom_batch(records: list) -> None:
    """Grade uploaded records as a background job."""
    start_job("/api/jobs/batch", "batch_job", json={"records": records})


def _show_job_results(job: dict) -> None:
    st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)
    results = (job.get("result") or {}).get("results", [])
    elapsed = 0.0
    if job.get("started_at") and job.get("finished_at"):
        from datetime import datetime

        elapsed = (datetime.fromisoformat(job["finished_at"]) - datetime.fromisoformat(job["started_at"])).total_seconds()
    _render_batch_results(results, elapsed)


def _render_batch_results(results: list, elapsed: float) -> None:
    """Render batch evaluation results with analytics."""

    # ── Batch Summary KPIs ───────────────────
    scores = [r.get("scores", {}).get("final_score", 0) for r in results if "scores" in r]
    grades = [r.get("scores", {}).get("grade", "F") for r in results if "scores" in r]

    if scores:
        avg_score = sum(scores) / len(scores)
        max_score = max(scores)
        min_score = min(scores)

        c1, c2, c3, c4 = st.columns(4)
        kpi_card(c1, "📊", "Evaluated", len(results), f"{elapsed:.1f}s total", "purple")
        kpi_card(c2, "🎯", "Avg Score", f"{avg_score:.1f}", f"Min: {min_score:.1f}", "blue")
        kpi_card(c3, "🏆", "Best Score", f"{max_score:.1f}", f"Max in batch", "green")

        # Most common grade
        from collections import Counter
        grade_counts = Counter(grades)
        most_common = grade_counts.most_common(1)[0] if grade_counts else ("N/A", 0)
        kpi_card(c4, "🏅", "Common Grade", most_common[0], f"{most_common[1]} students", "amber")

    # ── Score Distribution Chart ─────────────
    if scores:
        with styled_card("📈 Batch Score Distribution", f"Results from {len(results)} evaluations"):
            import plotly.graph_objects as go
            fig = go.Figure(data=[
                go.Histogram(
                    x=scores,
                    nbinsx=10,
                    marker_color="#8B5CF6",
                    marker_line_color="#7C3AED",
                    marker_line_width=1,
                )
            ])
            fig.update_layout(
                height=280,
                margin=dict(l=30, r=20, t=10, b=30),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(title="Final Score", showgrid=False, range=[0, 10.5]),
                yaxis=dict(title="Count", showgrid=True, gridcolor="#F1F5F9"),
                font=dict(family="Inter"),
            )
            st.plotly_chart(fig, use_container_width=True)

    fallback_count = sum(1 for r in results if r.get("warnings"))
    if fallback_count:
        st.warning(
            f"⚠️ {fallback_count} of {len(results)} answers were graded by the keyword fallback "
            "because no LLM provider was available. Add an API key in .env for real grading."
        )

    # ── Results Table ────────────────────────
    with styled_card("📋 Results Table", "Detailed scores for each evaluation"):
        table_data = []
        for r in results:
            s = r.get("scores", {})
            table_data.append({
                "ID": r.get("id", "-"),
                "Question": (r.get("question", "")[:50] + "...") if r.get("question") else "",
                "Final": s.get("final_score", 0),
                "Grade": s.get("grade", "-"),
                "LLM": s.get("llm_score", 0),
                "Similarity": s.get("similarity_score", 0),
                "Confidence": f"{s.get('confidence_score', 0) * 100:.0f}%",
                "Method": s.get("evaluation_method", "-"),
                "GT": r.get("ground_truth_score", "-"),
                "Review": "🚩" if (r.get("integrity") or {}).get("needs_review") else "",
                "Error": r.get("error", ""),
            })

        df = pd.DataFrame(table_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

        # CSV download
        csv = df.to_csv(index=False)
        st.download_button(
            "📥 Download CSV",
            data=csv,
            file_name="batch_results.csv",
            mime="text/csv",
        )

    # ── Individual Results (collapsible) ─────
    with st.expander(f"🔍 Detailed Results ({len(results)} evaluations)"):
        for i, r in enumerate(results):
            st.markdown(f"---\n**{r.get('id', i+1)}. {r.get('question', '')[:80]}**")
            render_evaluation_result(r, compact=True)
