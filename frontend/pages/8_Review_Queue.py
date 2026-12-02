"""
frontend/pages/8_Review_Queue.py
--------------------------------
Teacher review queue. Evaluations flagged by the pipeline (possible
manipulation, disagreeing gradings, unsupported evidence, keyword fallback)
wait here until a teacher approves the AI score or sets their own.

Reviewed answers then (1) guide the grader on later answers to the same
question and (2) train the score calibration.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)

from html import escape

import requests
import streamlit as st

from frontend.api import BACKEND, error_detail
from frontend.api import api
from frontend.components.ui import kpi_card, render_highlighted_answer, styled_card


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Human in the Loop</div>
            <h1 style="font-size: 1.8rem;">🧑‍🏫 Review Queue</h1>
            <p>Check the grades the system was unsure about. Your decisions are used as examples
            when grading later answers to the same question, and to calibrate the scoring.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    stats = _get("/api/analytics/dashboard") or {}
    queue = _get("/api/review/queue", params={"limit": 20}) or {"pending": 0, "evaluations": []}

    c1, c2, c3, c4 = st.columns(4)
    kpi_card(c1, "📥", "Waiting", queue.get("pending", 0), "flagged evaluations", "amber")
    kpi_card(c2, "✅", "Reviewed", stats.get("reviewed_count", 0), f"{stats.get('overridden_count', 0)} changed", "green")
    mae = stats.get("ai_teacher_mae")
    kpi_card(c3, "📏", "AI vs Teacher", "—" if mae is None else f"±{mae:.2f}", "mean score difference", "blue")
    kpi_card(c4, "🎯", "Calibration", _calibration_label(), "score model", "purple")

    st.markdown("")
    evaluations = queue.get("evaluations", [])
    if not evaluations:
        st.markdown(
            '<div class="soft-callout" style="text-align:center; padding:40px;">'
            "🎉 Nothing to review. Flagged evaluations will appear here.</div>",
            unsafe_allow_html=True,
        )
    for evaluation in evaluations:
        _render_item(evaluation)

    st.markdown("")
    _render_calibration_panel()


def _render_item(evaluation: dict) -> None:
    scores = evaluation.get("scores") or {}
    integrity = evaluation.get("integrity") or {}
    eval_id = evaluation["id"]
    final = evaluation.get("final_score") or 0.0
    title = (evaluation.get("question") or "")[:80]

    with st.expander(f"⚑ {title} — AI score {final:.1f}/10 ({evaluation.get('grade', '-')})"):
        reasons = integrity.get("review_reasons") or ["Flagged for review."]
        st.markdown("**Why it was flagged:**\n" + "\n".join(f"- {r}" for r in reasons))
        for flag in integrity.get("flags", []):
            if flag.get("matches"):
                st.caption("Matched text: " + ", ".join(f"“{m}”" for m in flag["matches"]))

        left, right = st.columns(2)
        with left:
            st.markdown("**Model answer**")
            st.markdown(
                f'<div class="soft-callout" style="white-space:pre-wrap;">{escape(evaluation.get("model_answer") or "")}</div>',
                unsafe_allow_html=True,
            )
        with right:
            criteria = scores.get("criteria_scores") or []
            answer = evaluation.get("student_answer") or ""
            if any(c.get("evidence_spans") for c in criteria):
                render_highlighted_answer(answer, criteria)
            else:
                st.markdown("**Student answer**")
                st.markdown(
                    f'<div class="soft-callout" style="white-space:pre-wrap;">{escape(answer)}</div>',
                    unsafe_allow_html=True,
                )

        consensus = scores.get("confidence_factors") or {}
        st.caption(
            f"LLM {scores.get('llm_score', 0):.1f} · similarity {scores.get('similarity_score', 0):.1f} · "
            f"confidence {(evaluation.get('confidence_score') or 0) * 100:.0f}% · "
            f"method {evaluation.get('evaluation_method', '-')}"
            + (f" · grading agreement {consensus['sample_agreement'] * 100:.0f}%"
               if consensus.get("sample_agreement") is not None else "")
        )

        score = st.slider("Your score", 0.0, 10.0, float(round(final * 2) / 2), 0.5, key=f"score_{eval_id}")
        comment = st.text_area(
            "Comment (shown to the grader as part of the example)",
            key=f"comment_{eval_id}",
            placeholder="e.g. Mentions the inputs but never explains where glucose comes from.",
        )
        b1, b2 = st.columns(2)
        if b1.button("✅ Approve AI score", key=f"approve_{eval_id}", use_container_width=True):
            _submit(eval_id, {"action": "approve", "feedback": comment})
        if b2.button("✏️ Save my score", key=f"override_{eval_id}", type="primary", use_container_width=True):
            _submit(eval_id, {"action": "override", "teacher_score": score, "feedback": comment})


def _submit(eval_id: str, payload: dict) -> None:
    reviewer = (st.session_state.get("user") or {}).get("display_name")
    if reviewer:
        payload["reviewer"] = reviewer
    try:
        resp = api.post(f"{BACKEND}/api/evaluations/{eval_id}/review", json=payload, timeout=15)
    except requests.RequestException as exc:
        st.error(f"Cannot reach the backend: {exc}")
        return
    if resp.status_code == 200:
        st.success("Saved.")
        st.rerun()
    else:
        st.error(f"Error ({resp.status_code}): {error_detail(resp)}")


def _render_calibration_panel() -> None:
    status = _get("/api/calibration") or {}
    with styled_card("🎯 Score Calibration", "Learn the scoring formula from your reviews"):
        st.markdown(
            "The default score is 40% similarity + 60% LLM. After you have reviewed enough answers, "
            "the system can fit a formula that matches your grades. It is only used if "
            "cross-validation shows it is more accurate than the default."
        )
        families = status.get("families") or {}
        for family, report in families.items():
            active = (status.get("active") or {}).get(family)
            st.markdown(
                f"- **{family}**: fitted on {report.get('n')} answers ({report.get('source')}), "
                f"error {report.get('mae_baseline', 0):.2f} → {report.get('mae_loo', 0):.2f} points "
                f"(cross-validated) · {'**in use**' if active else 'not in use'}"
            )
        if st.button("🔁 Recalibrate from reviews", use_container_width=True):
            try:
                resp = api.post(f"{BACKEND}/api/calibration/fit", json={"source": "reviews"}, timeout=60)
            except requests.RequestException as exc:
                st.error(f"Cannot reach the backend: {exc}")
                return
            if resp.status_code != 200:
                st.error(f"{error_detail(resp)}")
                return
            body = resp.json()
            for family, report in body.get("reports", {}).items():
                if "error" in report:
                    st.warning(f"{family}: {report['error']}")
                elif report.get("improves"):
                    st.success(
                        f"{family}: error {report['mae_baseline']:.2f} → {report['mae_loo']:.2f} points "
                        f"on {report['n']} answers. "
                        + ("Saved and in use." if report["n"] >= status.get("min_samples", 10)
                           else f"Saved; used once there are {status.get('min_samples', 10)}+ reviews.")
                    )
                else:
                    st.info(
                        f"{family}: no improvement over the default formula yet "
                        f"({report['mae_baseline']:.2f} vs {report['mae_loo']:.2f}); not saved."
                    )


def _calibration_label() -> str:
    status = _get("/api/calibration") or {}
    active = [f for f, on in (status.get("active") or {}).items() if on]
    return "Calibrated" if active else "Default"


def _get(path: str, params: dict = None):
    try:
        resp = api.get(f"{BACKEND}{path}", params=params, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return None
