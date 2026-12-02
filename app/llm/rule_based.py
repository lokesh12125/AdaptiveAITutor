"""
app/llm/rule_based.py
---------------------
Offline keyword-overlap estimate, used only when ALLOW_RULE_BASED_FALLBACK=true
and no LLM provider is available (off by default).

It cannot judge meaning or correctness — keyword lists can fool it — so every
criterion is derived from the same coverage number, the result is labelled
"rule-based" with a warning, and it is always sent to teacher review.
"""

from __future__ import annotations

from typing import Optional

from utils.preprocessing import preprocess


def evaluate_with_rules(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    *,
    weights: Optional[dict] = None,
    key_points: Optional[list] = None,
) -> dict:
    from app.rubric import CRITERIA, normalize_weights, weighted_total

    weights = normalize_weights(weights)
    points = [str(p) for p in (key_points or []) if str(p).strip()]
    reference_text = " ".join([model_answer or ""] + points) or question
    reference = {t for t in preprocess(reference_text).split() if len(t) > 2}
    student = set(preprocess(student_answer).split())
    coverage = len(reference & student) / len(reference) if reference else 0.0
    estimate = round(coverage * 10, 2)

    reason = "Offline estimate from keyword overlap with the reference; not an AI judgement."
    scores = {c.key: estimate for c in CRITERIA}
    criteria = [
        {"key": c.key, "criterion": c.label, "weight": weights[c.key], "score": estimate,
         "max_score": 10.0, "evidence": "", "reason": reason}
        for c in CRITERIA
    ]

    assessed = []
    for point in points:
        tokens = {t for t in preprocess(point).split() if len(t) > 2}
        share = len(tokens & student) / len(tokens) if tokens else 0.0
        status = "covered" if share >= 0.6 else "partial" if share >= 0.3 else "missing"
        assessed.append({"point": point, "status": status, "evidence": ""})

    missing_terms = sorted(reference - student, key=len, reverse=True)[:5]
    return {
        "score": weighted_total(scores, weights),
        "criteria_scores": criteria,
        "key_points": assessed,
        "missing_concepts": [p["point"] for p in assessed if p["status"] != "covered"] or missing_terms,
        "llm_verdict": None,
        "verdict_reason": "",
        "rubric_feedback": "",
        "strengths": [f"Mentions: {t}" for t in sorted(reference & student, key=len, reverse=True)[:5]],
        "weaknesses": [f"Does not mention: {t}" for t in missing_terms],
        "improvements": [],
        "feedback": f"Offline estimate: the answer shares {coverage:.0%} of the reference's key terms.",
        "model_answer": "",
        "manipulation_detected": False,
        "manipulation_note": "",
        "method": "rule-based",
    }
