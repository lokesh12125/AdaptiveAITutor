"""
frontend/components/ui.py
-------------------------
Premium UI components for ExplainGrade-AI.
Includes evaluation result rendering, pipeline visualization,
KPI cards, charts, and enterprise-grade display widgets.
"""

from html import escape as _esc
from typing import Union

import streamlit as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from contextlib import contextmanager
from experiments.plots import plot_single_score_breakdown


# ─────────────────────────────────────────────
# Core Layout Components
# ─────────────────────────────────────────────

def render_tags(title: str, values: list[str], tone: str) -> None:
    st.markdown(f"#### {title}")
    if not values:
        st.caption("None returned.")
        return
    tags = "".join(f'<span class="tag {tone}">{_esc(str(value))}</span>' for value in values)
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


# ─────────────────────────────────────────────
# KPI Dashboard Card
# ─────────────────────────────────────────────

def kpi_card(column, icon: str, label: str, value, note: str = "", color: str = "purple") -> None:
    """Render a colored KPI card with icon, label, value, and note."""
    column.markdown(
        f"""
        <div class="kpi-card {color}">
            <div class="kpi-icon">{icon}</div>
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────
# Grade Badge
# ─────────────────────────────────────────────

def _grade_css_class(grade: str) -> str:
    g = grade.upper().replace("+", "")
    if g in ("A",):
        return "grade-a"
    elif g in ("B",):
        return "grade-b"
    elif g in ("C",):
        return "grade-c"
    elif g in ("D",):
        return "grade-d"
    return "grade-f"

def _score_bar_color(score: float) -> str:
    if score >= 8:
        return "green"
    elif score >= 6:
        return "blue"
    elif score >= 4:
        return "amber"
    return "red"


# ─────────────────────────────────────────────
# Pipeline Trace Visualization
# ─────────────────────────────────────────────

def render_pipeline_trace(trace: list[dict]) -> None:
    """Render the agentic pipeline execution as a visual step tracker."""
    if not trace:
        return

    st.markdown("#### 🤖 AI Processing Pipeline")

    for i, step in enumerate(trace):
        name = step.get("name") or step.get("agent_name", f"Step {i+1}")
        icon = step.get("agent_icon", "🔧")
        desc = step.get("description", "")
        status = step.get("status", "completed")
        duration = step.get("duration_ms", 0)
        metadata = step.get("metadata", {})

        status_class = "completed" if status == "completed" else "failed"
        badge_class = "success" if status == "completed" else "error"
        badge_text = "✓ Done" if status == "completed" else "✗ Failed"

        meta_items = " · ".join(
            f"{k}: {v}" for k, v in metadata.items()
            if v is not None and k not in ("error",)
        ) if metadata else ""

        st.markdown(
            f"""
            <div class="pipeline-step {status_class}" style="animation-delay: {i * 0.1}s;">
                <div class="step-icon">{icon}</div>
                <div class="step-info">
                    <div class="step-name">{name}</div>
                    <div class="step-desc">{desc}{(' · ' + meta_items) if meta_items else ''}</div>
                </div>
                <div style="text-align: right;">
                    <div class="step-time">{duration:.0f}ms</div>
                    <span class="step-badge {badge_class}">{badge_text}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────
# Activity Timeline
# ─────────────────────────────────────────────

def render_activity_timeline(activities: list[dict]) -> None:
    """Render an activity timeline in the dashboard."""
    if not activities:
        st.markdown('<div class="soft-callout">No activity recorded yet. Run an evaluation to see activity here.</div>', unsafe_allow_html=True)
        return

    for activity in activities:
        action = activity.get("action", "evaluation")
        summary = activity.get("summary", "Activity")
        created_at = activity.get("created_at", "")
        if created_at and len(created_at) > 16:
            created_at = created_at[:16].replace("T", " ")

        st.markdown(
            f"""
            <div class="timeline-item">
                <div class="timeline-dot {action}"></div>
                <div class="timeline-content">
                    <div class="timeline-summary">{summary}</div>
                    <div class="timeline-time">{created_at}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────
# Premium Evaluation Result Renderer
# ─────────────────────────────────────────────

def render_evaluation_result(result: dict, elapsed: Union[float, None] = None, compact: bool = False) -> None:
    """Render a comprehensive, enterprise-grade evaluation result."""
    if "error" in result:
        st.error(result["error"])
        return

    scores = result.get("scores", {})
    feedback = result.get("feedback", {})
    pipeline_trace = result.get("pipeline_trace", [])
    processing_time = result.get("processing_time_ms")

    final_score = scores.get("final_score", 0)
    grade = scores.get("grade", "F")
    confidence = scores.get("confidence_score", 0)
    coverage = scores.get("concept_coverage", 0)
    sim_score = scores.get("similarity_score", 0)
    llm_score = scores.get("llm_score", 0)
    bloom = scores.get("bloom_name", "Remember")
    method = scores.get("evaluation_method", "rule-based")
    model_name = scores.get("model") or result.get("llm", {}).get("model")
    method_label = f"{method} · {model_name}" if model_name else method

    _render_review_banner(result)

    # ── Pipeline Trace ───────────────────────
    if pipeline_trace and not compact:
        render_pipeline_trace(pipeline_trace)
        st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

    with styled_card("📊 Evaluation Results", "Comprehensive scoring with explainable AI insights"):
        # Timing pill
        display_time = elapsed if elapsed is not None else (processing_time / 1000 if processing_time else None)
        if display_time is not None:
            st.markdown(
                f'<span class="status-pill">✓ Completed in {display_time:.1f}s</span> '
                f'<span class="status-pill" style="background: #F0FDF4; color: #166534; border-color: #BBF7D0;">{_esc(method_label)}</span>',
                unsafe_allow_html=True,
            )

        # ── Score Cards Row ──────────────────
        grade_class = _grade_css_class(grade)
        c1, c2, c3, c4, c5 = st.columns(5)

        c1.markdown(
            f"""
            <div style="text-align:center; padding: 10px 0;">
                <div class="grade-badge {grade_class}">{grade}</div>
                <div style="margin-top:8px; font-size:0.78rem; color:var(--subtext); font-weight:700;">GRADE</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        kpi_card(c2, "🎯", "Final Score", f"{final_score:.1f}/10", "Hybrid weighted", "purple")
        kpi_card(c3, "🧠", "LLM Score", f"{llm_score:.1f}/10", method, "blue")
        kpi_card(c4, "📐", "Similarity", f"{sim_score:.1f}/10", f"Cosine: {scores.get('raw_cosine_similarity', 0):.3f}", "cyan")
        kpi_card(c5, "🛡️", "Confidence", f"{confidence * 100:.0f}%", f"Coverage: {coverage * 100:.0f}%", "green")

        # ── Score Progress Bars ──────────────
        st.markdown("#### 📈 Score Breakdown")
        _render_score_bar("Final Score", final_score, 10)
        _render_score_bar("Similarity Score", sim_score, 10)
        _render_score_bar("LLM Score", llm_score, 10)
        _render_score_bar("Confidence", confidence * 100, 100)
        _render_score_bar("Concept Coverage", coverage * 100, 100)

        # ── Bloom's Level ────────────────────
        bloom_level = scores.get("bloom_level", 1)
        st.markdown(
            f"""
            <div style="margin: 16px 0; padding: 10px 16px; background: #EFF6FF; border-radius: 10px; border: 1px solid #BFDBFE;">
                <span style="font-weight:700; color:#1E40AF;">🎓 Bloom's Taxonomy:</span>
                <span style="color:#1E40AF;"> Level {bloom_level} — {bloom}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        _render_confidence_details(scores, result)

        if not compact:
            try:
                render_plot(plot_single_score_breakdown(scores))
            except Exception:
                pass

        # ── Feedback Summary ─────────────────
        st.markdown("#### 💬 AI Feedback")
        st.markdown(
            f'<div class="soft-callout">{_esc(feedback.get("summary", "No feedback returned."))}</div>',
            unsafe_allow_html=True,
        )

        render_highlighted_answer(result.get("student_answer", ""), scores.get("criteria_scores", []))

        # ── Rubric Criteria ──────────────────
        criteria = scores.get("criteria_scores", [])
        if criteria:
            st.markdown("#### 📏 Rubric Criteria Breakdown")
            for criterion in criteria:
                c_name = _esc(str(criterion.get("criterion", "Criterion")))
                c_score = criterion.get("score", 0)
                c_max = criterion.get("max_score", 10)
                c_evidence = _esc(str(criterion.get("evidence", "")))
                c_reason = _esc(str(criterion.get("reason", "")))

                pct = (c_score / c_max * 100) if c_max > 0 else 0
                bar_color = _score_bar_color(c_score)
                badge = _evidence_badge(criterion.get("evidence_status", ""))
                samples = criterion.get("sample_scores") or []
                samples_note = (
                    f"<span style='font-size:0.72rem; color:var(--subtext); margin-left:8px;'>gradings: "
                    + ", ".join(f"{x:.1f}" for x in samples) + "</span>"
                ) if len(samples) > 1 else ""
                st.markdown(
                    f"""
                    <div style="margin-bottom:14px; padding:12px 16px; background:rgba(255,255,255,0.6); border-radius:10px; border:1px solid var(--border);">
                        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                            <span style="font-weight:700; font-size:0.9rem; color:var(--text);">{c_name}{badge}{samples_note}</span>
                            <span style="font-weight:800; color:var(--primary);">{c_score:.1f}/{c_max}</span>
                        </div>
                        <div class="score-bar-container"><div class="score-bar {bar_color}" style="width:{pct}%;"></div></div>
                        {"<div style='font-size:0.8rem; color:var(--subtext); margin-top:4px;'><b>Evidence:</b> " + c_evidence + "</div>" if c_evidence else ""}
                        {"<div style='font-size:0.8rem; color:var(--subtext);'><b>Reason:</b> " + c_reason + "</div>" if c_reason else ""}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # ── Strengths & Missing Concepts ─────
        left, right = st.columns(2)
        with left:
            render_tags("✅ Strengths", feedback.get("strengths", []), "good")
        with right:
            render_tags("⚠️ Missing Concepts", feedback.get("missing_concepts", []), "warn")

        # ── Adaptive Feedback ────────────────
        adaptive = feedback.get("adaptive_feedback", {})
        if adaptive and not compact:
            level = adaptive.get("level", "unknown")
            level_icon = {"beginner": "🌱", "intermediate": "📘", "advanced": "🏆"}.get(level, "📝")
            st.markdown(f"#### {level_icon} Adaptive Feedback ({level.title()} Level)")
            st.markdown(
                f'<div class="soft-callout">{_esc(adaptive.get("explanation", ""))}</div>',
                unsafe_allow_html=True,
            )

            next_steps = adaptive.get("next_steps", [])
            if next_steps:
                st.markdown("**Recommended Next Steps:**")
                for step in next_steps:
                    st.write(f"→ {step}")

        # ── Practice Questions ───────────────
        practice = feedback.get("practice_questions", [])
        if practice and not compact:
            st.markdown("#### 📝 Practice Questions")
            for i, q in enumerate(practice, 1):
                st.markdown(f"`Q{i}.` {q}")

        # ── Learning Resources ───────────────
        resources = feedback.get("learning_resources", [])
        if resources and not compact:
            st.markdown("#### 📚 Learning Resources")
            for res in resources:
                priority_color = {"High": "#EF4444", "Medium": "#F59E0B", "Low": "#10B981"}.get(res.get("priority", "Medium"), "#6B7280")
                st.markdown(
                    f"""<div style="padding:8px 14px; margin-bottom:6px; border-radius:8px; background:#F8FAFC; border:1px solid var(--border);">
                        <span style="font-weight:700;">{_esc(str(res.get('type', '')))}</span>
                        <span style="float:right; font-size:0.75rem; font-weight:700; color:{priority_color};">{_esc(str(res.get('priority', '')))}</span>
                        <br><span style="font-size:0.85rem; color:var(--subtext);">{_esc(str(res.get('description', '')))}</span>
                    </div>""",
                    unsafe_allow_html=True,
                )

        # ── Revision Notes ───────────────────
        revision = feedback.get("revision_notes", [])
        if revision and not compact:
            with st.expander("📌 Revision Notes"):
                for note in revision:
                    st.write(note)

        # ── Improvement Tips ─────────────────
        tips = feedback.get("improvement_tips", [])
        if tips:
            st.markdown("#### 💡 Improvement Tips")
            for tip in tips:
                st.write(f"→ {tip}")

        # ── Retrieved References ─────────────
        refs = result.get("retrieved_references", [])
        if refs and not compact:
            with st.expander(f"📚 Retrieved Evidence ({len(refs)} chunks)"):
                for ref in refs:
                    score_val = ref.get("score", 0)
                    st.markdown(
                        f"""<div class="soft-callout" style="margin-bottom:8px;">
                            <b>Rank {ref.get('rank', '-')}</b> · Similarity: {score_val:.3f} · 📄 {_esc(str(ref.get('source', '')))}<br>
                            <span style="color:var(--subtext);">{_esc(str(ref.get('text', ''))[:300])}</span>
                        </div>""",
                        unsafe_allow_html=True,
                    )

        # ── Raw JSON ─────────────────────────
        with st.expander("🔧 Raw JSON Response"):
            st.json(result)


def _render_review_banner(result: dict) -> None:
    """Show fallback warnings, manipulation flags and other review reasons."""
    for warning in result.get("warnings", []):
        st.warning(f"⚠️ {warning}")

    integrity = result.get("integrity") or {}
    flags = integrity.get("flags", [])
    manipulation = [f for f in flags if f.get("type") in ("prompt_injection_pattern", "manipulation_detected")]
    if manipulation:
        lines = []
        for flag in manipulation:
            detail = flag.get("detail", "")
            matches = flag.get("matches") or []
            if matches:
                detail += " Matched: " + ", ".join(f"“{m}”" for m in matches)
            lines.append(f"- {detail}")
        st.error(
            "🚩 **Needs teacher review — possible attempt to manipulate the grader.**\n\n"
            + "\n".join(lines)
        )

    other = [r for r in integrity.get("review_reasons", []) if not r.startswith("Possible attempt")]
    review = result.get("review") or {}
    if review.get("status") in ("approved", "overridden"):
        st.success(
            f"🧑‍🏫 Reviewed by a teacher: {review.get('status')} "
            f"(teacher score {review.get('teacher_score', 0):.1f}/10)"
        )
    elif other:
        st.info("🔎 **Flagged for teacher review:**\n\n" + "\n".join(f"- {r}" for r in other))


_EVIDENCE_BADGES = {
    "verified": ("✓ quote verified", "#166534", "#DCFCE7"),
    "approximate": ("≈ near-exact quote", "#854D0E", "#FEF9C3"),
    "not_found": ("⚠ quote not in answer", "#991B1B", "#FEE2E2"),
    "none": ("no quote", "#475569", "#F1F5F9"),
}


def _evidence_badge(status: str) -> str:
    if status not in _EVIDENCE_BADGES:
        return ""
    label, color, bg = _EVIDENCE_BADGES[status]
    return (
        f'<span style="font-size:0.72rem; font-weight:700; color:{color}; background:{bg}; '
        f'padding:2px 8px; border-radius:999px; margin-left:8px;">{label}</span>'
    )


def _highlight_color(score: float) -> str:
    if score >= 7:
        return "rgba(16, 185, 129, 0.28)"
    if score >= 4:
        return "rgba(245, 158, 11, 0.30)"
    return "rgba(239, 68, 68, 0.25)"


def render_highlighted_answer(answer: str, criteria: list) -> None:
    """Show the student answer with each criterion's quoted evidence highlighted."""
    spans = []
    for criterion in criteria or []:
        for start, end in criterion.get("evidence_spans") or []:
            if 0 <= start < end <= len(answer):
                spans.append((start, end, criterion))
    if not answer or not spans:
        return

    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    html_parts, cursor = [], 0
    for start, end, criterion in spans:
        if start < cursor:
            continue  # overlapping quote; keep the first one
        html_parts.append(_esc(answer[cursor:start]))
        title = _esc(f"{criterion.get('criterion', '')}: {criterion.get('score', 0):.1f}/10")
        html_parts.append(
            f'<mark title="{title}" style="background:{_highlight_color(float(criterion.get("score", 0)))}; '
            f'padding:1px 2px; border-radius:4px;">{_esc(answer[start:end])}</mark>'
        )
        cursor = end
    html_parts.append(_esc(answer[cursor:]))

    st.markdown("#### 🖍️ Evidence in the Student Answer")
    st.markdown(
        f'<div class="soft-callout" style="white-space:pre-wrap; line-height:1.7;">{"".join(html_parts)}</div>'
        '<div style="font-size:0.75rem; color:var(--subtext); margin-top:4px;">'
        "Highlighted text is what the grader quoted as evidence (hover for the criterion). "
        "Green: criterion scored 7+, amber: 4–7, red: below 4.</div>",
        unsafe_allow_html=True,
    )


def _render_confidence_details(scores: dict, result: dict) -> None:
    factors = scores.get("confidence_factors") or {}
    consensus = (result.get("llm") or {}).get("consensus") or {}
    calibration = scores.get("calibration") or {}
    labels = {
        "sample_agreement": "Agreement between gradings",
        "evidence_verified": "Quoted evidence found in answer",
        "method_reliability": "Grading method",
        "similarity_llm_agreement": "Similarity vs LLM agreement",
    }
    with st.expander("🛡️ How confident is this grade?"):
        if consensus.get("samples", 1) > 1:
            graders = ", ".join(
                f"{g['score']:.1f} ({g['provider']})" for g in consensus.get("graders", [])
            ) or ", ".join(f"{x:.1f}" for x in consensus.get("scores", []))
            st.markdown(
                f"**{consensus['samples']} independent gradings:** {graders} → median "
                f"**{consensus.get('median', 0):.1f}**, spread {consensus.get('spread', 0):.1f}"
            )
        else:
            st.caption("Graded once (set GRADING_SAMPLES ≥ 2 to measure agreement between gradings).")
        for key, label in labels.items():
            value = factors.get(key)
            shown = "not available" if value is None else f"{value * 100:.0f}%"
            st.markdown(f"- {label}: **{shown}**")
        if calibration.get("applied"):
            st.markdown(
                f"- Calibrated score (fitted on {calibration.get('n')} graded answers, "
                f"{calibration.get('source')}); uncalibrated formula gave "
                f"{calibration.get('uncalibrated_score', 0):.1f}."
            )


def _render_score_bar(label: str, value: float, max_val: float) -> None:
    """Render a labeled score progress bar."""
    pct = min(100, max(0, (value / max_val) * 100)) if max_val > 0 else 0
    color = _score_bar_color(value if max_val == 10 else value / 10)
    display = f"{value:.1f}" if max_val <= 10 else f"{value:.0f}%"
    st.markdown(
        f"""
        <div style="display:flex; align-items:center; gap:10px; margin-bottom:6px;">
            <span style="min-width:130px; font-size:0.82rem; font-weight:600; color:var(--subtext);">{label}</span>
            <div class="score-bar-container" style="flex:1;"><div class="score-bar {color}" style="width:{pct}%;"></div></div>
            <span style="min-width:50px; text-align:right; font-size:0.85rem; font-weight:700; color:var(--text);">{display}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
