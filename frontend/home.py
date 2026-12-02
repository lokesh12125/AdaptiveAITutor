"""
frontend/home.py
----------------
Enterprise dashboard with KPI cards, charts, recent evaluations, and activity timeline.
"""

import streamlit as st
from frontend.components.ui import kpi_card, styled_card, render_activity_timeline

from frontend.api import BACKEND
from frontend.api import api


def render() -> None:
    """Render the enterprise dashboard."""

    # ── Hero Section ─────────────────────────
    st.markdown(
        """
        <div class="hero">
            <div class="hero-kicker">Enterprise AI Assessment Platform</div>
            <h1>ExplainGrade-AI</h1>
            <p>
                Industry-grade descriptive answer evaluation powered by LLMs, RAG retrieval,
                explainable AI, and agentic workflows. Evaluate, analyze, and improve student
                performance with real-time AI insights.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Load Dashboard Stats ─────────────────
    stats = _load_dashboard_stats()
    activities = _load_recent_activity()

    # ── KPI Cards Row ────────────────────────
    c1, c2, c3, c4, c5, c6 = st.columns(6)

    kpi_card(c1, "📊", "Evaluations",
             stats.get("total_evaluations", 0),
             f"{stats.get('today_evaluations', 0)} today", "purple")
    kpi_card(c2, "🎯", "Avg Score",
             f"{stats.get('average_score', 0):.1f}",
             "out of 10", "blue")
    kpi_card(c3, "📐", "Avg Similarity",
             f"{stats.get('average_similarity', 0):.1f}",
             "semantic match", "cyan")
    kpi_card(c4, "🛡️", "Avg Confidence",
             f"{stats.get('average_confidence', 0) * 100:.0f}%",
             "evaluation reliability", "green")
    kpi_card(c5, "📚", "Documents",
             stats.get("documents_indexed", 0),
             f"{stats.get('total_chunks', 0)} chunks", "amber")
    kpi_card(c6, "⏱️", "Avg Time",
             f"{stats.get('average_processing_time_ms', 0):.0f}ms",
             "per evaluation", "rose")

    review_count = stats.get("needs_review_count", 0)
    if review_count:
        st.info(
            f"🔎 {review_count} evaluation(s) are flagged for teacher review "
            "(possible grader manipulation or keyword-fallback grading)."
        )

    st.markdown("")

    # ── Charts Section ───────────────────────
    left_col, right_col = st.columns([3, 2])

    with left_col:
        with styled_card("📈 Score Distribution", "Distribution of final scores across all evaluations"):
            score_dist = stats.get("score_distribution", {})
            if score_dist and any(v > 0 for v in score_dist.values()):
                import plotly.graph_objects as go
                colors = ["#EF4444", "#F97316", "#F59E0B", "#3B82F6", "#10B981"]
                fig = go.Figure(data=[
                    go.Bar(
                        x=list(score_dist.keys()),
                        y=list(score_dist.values()),
                        marker_color=colors,
                        marker_line_width=0,
                        text=list(score_dist.values()),
                        textposition="outside",
                        textfont=dict(size=12, weight="bold"),
                    )
                ])
                fig.update_layout(
                    height=280,
                    margin=dict(l=20, r=20, t=10, b=30),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title="Score Range", showgrid=False),
                    yaxis=dict(title="Count", showgrid=True, gridcolor="#F1F5F9"),
                    font=dict(family="Inter", size=12),
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.markdown(
                    '<div class="soft-callout" style="text-align:center; padding:40px;">📊 Run some evaluations to see score distribution here.</div>',
                    unsafe_allow_html=True,
                )

    with right_col:
        with styled_card("🏅 Grade Distribution", "Letter grades across evaluations"):
            grade_dist = stats.get("grade_distribution", {})
            if grade_dist and any(v > 0 for v in grade_dist.values()):
                import plotly.graph_objects as go
                grade_colors = {
                    "A+": "#059669", "A": "#10B981",
                    "B": "#3B82F6",
                    "C": "#F59E0B",
                    "D": "#F97316",
                    "F": "#EF4444",
                }
                labels = list(grade_dist.keys())
                values = list(grade_dist.values())
                colors = [grade_colors.get(g, "#8B5CF6") for g in labels]
                fig = go.Figure(data=[
                    go.Pie(
                        labels=labels,
                        values=values,
                        marker_colors=colors,
                        hole=0.45,
                        textinfo="label+value",
                        textfont=dict(size=13, weight="bold"),
                    )
                ])
                fig.update_layout(
                    height=280,
                    margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    showlegend=False,
                    font=dict(family="Inter"),
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.markdown(
                    '<div class="soft-callout" style="text-align:center; padding:40px;">🏅 Grade distribution will appear after evaluations.</div>',
                    unsafe_allow_html=True,
                )

    # ── Weekly Trend & Activity ──────────────
    trend_col, activity_col = st.columns([3, 2])

    with trend_col:
        with styled_card("📅 Weekly Trend", "Evaluations and average scores over the last 7 days"):
            weekly = stats.get("weekly_trend", [])
            if weekly and any(d.get("count", 0) > 0 for d in weekly):
                import plotly.graph_objects as go
                dates = [d["date"] for d in weekly]
                counts = [d["count"] for d in weekly]
                avgs = [d.get("avg_score") for d in weekly]
                fig = go.Figure()
                fig.add_trace(go.Bar(
                    x=dates, y=counts, name="Evaluations",
                    marker_color="#C4B5FD",
                    text=counts, textposition="outside",
                ))
                fig.add_trace(go.Scatter(
                    x=dates,
                    y=[a if a is not None else 0 for a in avgs],
                    name="Avg Score",
                    mode="lines+markers",
                    line=dict(color="#8B5CF6", width=3),
                    marker=dict(size=8),
                    yaxis="y2",
                ))
                fig.update_layout(
                    height=260,
                    margin=dict(l=20, r=20, t=10, b=30),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(showgrid=False),
                    yaxis=dict(title="Count", showgrid=True, gridcolor="#F1F5F9"),
                    yaxis2=dict(title="Avg Score", overlaying="y", side="right", range=[0, 10]),
                    legend=dict(orientation="h", y=1.12),
                    font=dict(family="Inter", size=11),
                    barmode="group",
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.markdown(
                    '<div class="soft-callout" style="text-align:center; padding:40px;">📅 Weekly trends will appear as you evaluate answers.</div>',
                    unsafe_allow_html=True,
                )

    with activity_col:
        with styled_card("🕐 Recent Activity", "Latest actions across the platform"):
            render_activity_timeline(activities)

    # ── Top Missed Concepts ──────────────────
    top_missed = stats.get("top_missed_concepts", [])
    if top_missed:
        with styled_card("⚠️ Most Missed Concepts", "Concepts students most frequently fail to address"):
            for item in top_missed:
                concept = item.get("concept", "")
                count = item.get("count", 0)
                st.markdown(
                    f"""<div style="display:flex; align-items:center; justify-content:space-between; padding:8px 12px; margin-bottom:4px; border-radius:8px; background:#FFFBEB; border:1px solid #FDE68A;">
                        <span style="font-weight:600; color:#92400E;">{concept.title()}</span>
                        <span class="tag warn">{count} occurrences</span>
                    </div>""",
                    unsafe_allow_html=True,
                )

    # ── Recent Evaluations Table ─────────────
    recent_evals = _load_recent_evaluations()
    if recent_evals:
        with styled_card("📋 Recent Evaluations", "Latest evaluation results with scores and status"):
            import pandas as pd
            df = pd.DataFrame(recent_evals)
            display_cols = [c for c in ["question", "final_score", "grade", "confidence_score", "evaluation_method", "status", "created_at"] if c in df.columns]
            if display_cols:
                df_display = df[display_cols].copy()
                df_display.columns = [c.replace("_", " ").title() for c in display_cols]
                st.dataframe(df_display, use_container_width=True, hide_index=True)

    # ── Feature Cards ────────────────────────
    st.markdown("")
    feature_cols = st.columns(4)
    features = [
        ("✍️", "Text Evaluation", "Evaluate descriptive answers with AI-powered scoring and rubric analysis"),
        ("📄", "File / OCR", "Upload PDFs or images — OCR extracts text and evaluates automatically"),
        ("📦", "Batch Processing", "Evaluate multiple answers in parallel with detailed analytics"),
        ("📚", "Teacher Documents", "Upload reference materials to build a knowledge base for RAG retrieval"),
    ]
    for col, (icon, title, desc) in zip(feature_cols, features):
        col.markdown(
            f"""
            <div class="metric-card" style="text-align:center; min-height:140px;">
                <div style="font-size:2rem; margin-bottom:8px;">{icon}</div>
                <div style="font-weight:750; color:var(--text); margin-bottom:6px;">{title}</div>
                <div style="font-size:0.82rem; color:var(--subtext); line-height:1.4;">{desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────
# Data Loading Helpers
# ─────────────────────────────────────────────

def _load_dashboard_stats() -> dict:
    try:
        r = api.get(f"{BACKEND}/api/analytics/dashboard", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {
        "total_evaluations": 0, "average_score": 0, "average_similarity": 0,
        "average_confidence": 0, "average_processing_time_ms": 0,
        "today_evaluations": 0, "week_evaluations": 0,
        "documents_indexed": 0, "total_chunks": 0,
        "grade_distribution": {}, "score_distribution": {},
        "top_missed_concepts": [], "weekly_trend": [],
    }


def _load_recent_activity() -> list[dict]:
    try:
        r = api.get(f"{BACKEND}/api/activity/recent?limit=8", timeout=5)
        if r.status_code == 200:
            return r.json().get("activities", [])
    except Exception:
        pass
    return []


def _load_recent_evaluations() -> list[dict]:
    try:
        r = api.get(f"{BACKEND}/api/evaluations/history?limit=10", timeout=5)
        if r.status_code == 200:
            return r.json().get("evaluations", [])
    except Exception:
        pass
    return []
