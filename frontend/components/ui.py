from typing import Union

import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from contextlib import contextmanager
from experiments.plots import plot_single_score_breakdown

def render_tags(title: str, values: list[str], tone: str) -> None:
    st.markdown(f"#### {title}")
    if not values:
        st.caption("None returned.")
        return
    tags = "".join(f'<span class="tag {tone}">{value}</span>' for value in values)
    st.markdown(tags, unsafe_allow_html=True)

def card_open(title: str, subtitle: str = "") -> None:
    st.markdown(
        f"""
        <div class="card">
            <div class="card-title">{title}</div>
            <div class="card-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )

def card_close() -> None:
    st.markdown("</div>", unsafe_allow_html=True)

@contextmanager
def styled_card(title: str, subtitle: str = ""):
    card_open(title, subtitle)
    try:
        yield
    finally:
        card_close()

def muted_label(label: str) -> None:
    st.markdown(f'<div class="mini-label">{label}</div>', unsafe_allow_html=True)

def metric_card(column, label: str, value, note: str) -> None:
    column.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_file_row(name: str, size: int) -> None:
    st.markdown(
        f"""
        <div class="file-row">
            <div>
                <div class="file-name">📄 {name}</div>
                <div class="file-meta">{format_file_size(size)}</div>
            </div>
            <span class="status-pill">Ready</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_plot(fig) -> None:
    st.pyplot(fig, use_container_width=True)
    plt.close(fig)

def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit - 3]}..."

def format_file_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"

def render_evaluation_result(result: dict, elapsed: Union[float, None] = None, compact: bool = False) -> None:
    if "error" in result:
        st.error(result["error"])
        return

    scores = result["scores"]
    feedback = result["feedback"]
    with styled_card("📊 Results", "Dashboard-style evaluation summary and feedback."):
        if elapsed is not None:
            st.markdown(f'<span class="status-pill">Completed in {elapsed:.1f}s</span>', unsafe_allow_html=True)

        cols = st.columns(4)
        metric_card(cols[0], "Final Score", scores.get("final_score", 0), "Hybrid grade")
        metric_card(cols[1], "Grade", scores.get("grade", "F"), "Letter grade")
        metric_card(cols[2], "Evaluator", scores.get("llm_score", 0), scores.get("evaluation_method", "rule-based"))
        metric_card(cols[3], "Similarity", scores.get("similarity_score", 0), "Semantic match")

        if not compact:
            try:
                render_plot(plot_single_score_breakdown(scores))
            except Exception:
                pass

        st.markdown("#### 💬 Feedback")
        st.markdown(
            f'<div class="soft-callout">{feedback.get("summary", "No feedback returned.")}</div>',
            unsafe_allow_html=True,
        )

        if scores.get("criteria_scores"):
            st.markdown("#### 📏 Rubric Criteria")
            st.dataframe(pd.DataFrame(scores["criteria_scores"]), use_container_width=True, hide_index=True)

        left, right = st.columns(2)
        with left:
            render_tags("Strengths", feedback.get("strengths", []), "good")
        with right:
            render_tags("Missing Concepts", feedback.get("missing_concepts", []), "warn")

        tips = feedback.get("improvement_tips", [])
        if tips:
            st.markdown("#### Next steps")
            for tip in tips:
                st.write(f"- {tip}")

        with st.expander("Raw JSON"):
            st.json(result)
