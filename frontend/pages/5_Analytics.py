"""
frontend/pages/5_Analytics.py
-----------------------------
Teacher analytics dashboard with class performance insights.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)


import streamlit as st
import pandas as pd

from frontend.components.ui import styled_card, kpi_card

from frontend.api import BACKEND
from frontend.api import api


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Insights & Analytics</div>
            <h1 style="font-size: 1.8rem;">📈 Analytics Dashboard</h1>
            <p>Comprehensive analytics on student performance, common weaknesses, and evaluation patterns.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    stats = _load_stats()
    evaluations = _load_evaluations(limit=100)

    if not evaluations:
        st.markdown(
            '<div class="soft-callout" style="text-align:center; padding:60px;">📊 No evaluations yet. Run some evaluations to see analytics here.</div>',
            unsafe_allow_html=True,
        )
        return

    # ── Summary KPIs ─────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    kpi_card(c1, "📊", "Total", stats.get("total_evaluations", 0), "evaluations", "purple")
    kpi_card(c2, "🎯", "Avg Score", f"{stats.get('average_score', 0):.1f}", "out of 10", "blue")
    kpi_card(c3, "📐", "Avg Similarity", f"{stats.get('average_similarity', 0):.1f}", "semantic", "cyan")
    kpi_card(c4, "🛡️", "Confidence", f"{stats.get('average_confidence', 0) * 100:.0f}%", "average", "green")
    kpi_card(c5, "📅", "This Week", stats.get("week_evaluations", 0), "evaluations", "amber")

    st.markdown("")

    # ── Score Distribution ───────────────────
    col1, col2 = st.columns(2)

    with col1:
        with styled_card("📊 Score Distribution", "How scores are distributed across evaluations"):
            score_dist = stats.get("score_distribution", {})
            if score_dist:
                import plotly.graph_objects as go
                colors = ["#EF4444", "#F97316", "#F59E0B", "#3B82F6", "#10B981"]
                fig = go.Figure(data=[
                    go.Bar(
                        x=list(score_dist.keys()),
                        y=list(score_dist.values()),
                        marker_color=colors,
                        text=list(score_dist.values()),
                        textposition="outside",
                    )
                ])
                fig.update_layout(
                    height=300, margin=dict(l=20, r=20, t=10, b=30),
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title="Score Range"),
                    yaxis=dict(title="Count", showgrid=True, gridcolor="#F1F5F9"),
                    font=dict(family="Inter"),
                )
                st.plotly_chart(fig, use_container_width=True)

    with col2:
        with styled_card("🏅 Grade Breakdown", "Distribution of letter grades"):
            grade_dist = stats.get("grade_distribution", {})
            if grade_dist:
                import plotly.graph_objects as go
                grade_colors = {"A+": "#059669", "A": "#10B981", "B": "#3B82F6", "C": "#F59E0B", "D": "#F97316", "F": "#EF4444"}
                fig = go.Figure(data=[
                    go.Pie(
                        labels=list(grade_dist.keys()),
                        values=list(grade_dist.values()),
                        marker_colors=[grade_colors.get(g, "#8B5CF6") for g in grade_dist.keys()],
                        hole=0.4,
                        textinfo="label+value",
                    )
                ])
                fig.update_layout(
                    height=300, margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="rgba(0,0,0,0)", showlegend=False, font=dict(family="Inter"),
                )
                st.plotly_chart(fig, use_container_width=True)

    # ── Most Missed Concepts ─────────────────
    missed = stats.get("top_missed_concepts", [])
    if missed:
        with styled_card("⚠️ Most Missed Concepts", "Concepts that students frequently fail to address"):
            import plotly.graph_objects as go
            concepts = [m["concept"].title() for m in missed]
            counts = [m["count"] for m in missed]
            fig = go.Figure(data=[
                go.Bar(
                    x=counts, y=concepts,
                    orientation="h",
                    marker_color="#F59E0B",
                    text=counts, textposition="outside",
                )
            ])
            fig.update_layout(
                height=250, margin=dict(l=20, r=40, t=10, b=10),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(title="Occurrences", showgrid=True, gridcolor="#F1F5F9"),
                yaxis=dict(autorange="reversed"),
                font=dict(family="Inter"),
            )
            st.plotly_chart(fig, use_container_width=True)

    # ── Weekly Trend ─────────────────────────
    weekly = stats.get("weekly_trend", [])
    if weekly and any(d.get("count", 0) > 0 for d in weekly):
        with styled_card("📅 Weekly Activity Trend", "Evaluations and average scores over the past 7 days"):
            import plotly.graph_objects as go
            dates = [d["date"] for d in weekly]
            counts = [d["count"] for d in weekly]
            avgs = [d.get("avg_score") or 0 for d in weekly]
            fig = go.Figure()
            fig.add_trace(go.Bar(x=dates, y=counts, name="Evaluations", marker_color="#C4B5FD"))
            fig.add_trace(go.Scatter(x=dates, y=avgs, name="Avg Score", mode="lines+markers",
                                     line=dict(color="#8B5CF6", width=3), yaxis="y2"))
            fig.update_layout(
                height=280, margin=dict(l=20, r=20, t=10, b=30),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(title="Count", showgrid=True, gridcolor="#F1F5F9"),
                yaxis2=dict(title="Avg Score", overlaying="y", side="right", range=[0, 10]),
                legend=dict(orientation="h", y=1.12), font=dict(family="Inter"),
            )
            st.plotly_chart(fig, use_container_width=True)

    # ── All Evaluations Table ────────────────
    with styled_card("📋 All Evaluations", f"{len(evaluations)} records"):
        df = pd.DataFrame(evaluations)
        display_cols = [c for c in ["question", "final_score", "grade", "confidence_score", "evaluation_method", "status", "created_at"] if c in df.columns]
        if display_cols:
            st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

            csv = df[display_cols].to_csv(index=False)
            st.download_button("📥 Export CSV", data=csv, file_name="evaluations_export.csv", mime="text/csv")


def _load_stats() -> dict:
    try:
        r = api.get(f"{BACKEND}/api/analytics/dashboard", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def _load_evaluations(limit: int = 100) -> list:
    try:
        r = api.get(f"{BACKEND}/api/evaluations/history", params={"limit": limit}, timeout=5)
        if r.status_code == 200:
            return r.json().get("evaluations", [])
    except Exception:
        pass
    return []
