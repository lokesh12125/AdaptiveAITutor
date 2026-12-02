"""
app/rubric.py
-------------
The scoring rubric: criteria, weights, verdicts and the score formula.

Every answer is scored on the same seven criteria (0–10 each). The total is a
weighted average of those criteria, so it can always be explained:

    total (0–10) = Σ weightᵢ × scoreᵢ / Σ weightᵢ
    marks        = total / 10 × max_marks

A verdict label (correct, partially correct, incomplete, incorrect,
irrelevant, generic, copied, invalid) is then decided by fixed rules from the
criterion scores and the screening checks. Some verdicts cap the total, so
that a well-written answer that is wrong or off-topic cannot collect marks
for presentation alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    default_weight: float
    description: str
    needs_evidence: bool  # a high score must be backed by a quote from the answer


CRITERIA = (
    Criterion("correctness", "Correctness", 30,
              "Statements are technically accurate, with no errors or misconceptions.", True),
    Criterion("completeness", "Completeness", 20,
              "Covers the key points the question expects.", True),
    Criterion("technical_depth", "Technical depth", 15,
              "Explains how and why (mechanisms, trade-offs, internals), not just definitions.", True),
    Criterion("relevance", "Relevance", 10,
              "Answers the question that was asked and stays on topic.", False),
    Criterion("clarity", "Clarity", 10,
              "Well structured, precise terminology, easy to follow.", False),
    Criterion("examples", "Examples", 10,
              "Uses examples, use-cases, code or analogies where they help.", True),
    Criterion("originality", "Originality", 5,
              "Written in the student's own words, not copied or templated.", False),
)
CRITERIA_BY_KEY = {c.key: c for c in CRITERIA}
CRITERION_KEYS = tuple(c.key for c in CRITERIA)
DEFAULT_WEIGHTS = {c.key: c.default_weight for c in CRITERIA}

VERDICTS = {
    "correct": "Correct",
    "partially_correct": "Partially correct",
    "incomplete": "Incomplete",
    "incorrect": "Incorrect",
    "irrelevant": "Irrelevant",
    "generic": "Generic / vague",
    "copied": "Copied",
    "invalid": "Not a valid answer",
}
LLM_VERDICTS = ("correct", "partially_correct", "incomplete", "incorrect", "irrelevant", "generic")

# Maximum total (out of 10) for verdicts that must not earn presentation marks.
VERDICT_CAPS = {"invalid": 0.0, "irrelevant": 1.0, "incorrect": 3.0, "generic": 4.0}

DIFFICULTIES = ("easy", "medium", "hard")


class RubricError(ValueError):
    pass


def normalize_weights(weights: Optional[dict]) -> Dict[str, float]:
    """Validate teacher weights; missing criteria get 0. Returns weights summing to 100."""
    if not weights:
        return dict(DEFAULT_WEIGHTS)
    unknown = set(weights) - set(CRITERION_KEYS)
    if unknown:
        raise RubricError(f"Unknown rubric criteria: {', '.join(sorted(unknown))}.")
    cleaned = {}
    for key in CRITERION_KEYS:
        try:
            value = float(weights.get(key, 0) or 0)
        except (TypeError, ValueError) as exc:
            raise RubricError(f"Weight for {key} must be a number.") from exc
        if value < 0:
            raise RubricError("Weights cannot be negative.")
        cleaned[key] = value
    total = sum(cleaned.values())
    if total <= 0:
        raise RubricError("At least one criterion needs a positive weight.")
    return {k: round(v / total * 100, 2) for k, v in cleaned.items()}


def weighted_total(scores: Dict[str, float], weights: Dict[str, float]) -> float:
    """Weighted average of criterion scores (0–10)."""
    total_weight = sum(weights.values())
    value = sum(weights[k] * float(scores.get(k, 0)) for k in weights) / total_weight
    return round(max(0.0, min(10.0, value)), 2)


def decide_verdict(
    scores: Dict[str, float],
    total: float,
    llm_verdict: Optional[str] = None,
    *,
    invalid: bool = False,
    off_topic: bool = False,
    copied: bool = False,
) -> tuple:
    """(verdict, reason) from fixed rules, applied in order."""
    s = {k: float(scores.get(k, 0)) for k in CRITERION_KEYS}
    if invalid:
        return "invalid", "The answer is not meaningful text."
    if off_topic or s["relevance"] <= 2:
        return "irrelevant", "The answer does not address the question that was asked."
    if s["correctness"] <= 3:
        return "incorrect", "The answer's main claims are wrong or contain serious misconceptions."
    generic_by_scores = s["technical_depth"] <= 2 and s["examples"] <= 2 and s["completeness"] <= 4
    if (llm_verdict == "generic" and s["technical_depth"] <= 4) or (generic_by_scores and s["correctness"] <= 5):
        return "generic", "The answer stays vague and gives little concrete technical content."
    if copied:
        return "copied", "The answer matches another text almost word for word."
    if total >= 8 and s["correctness"] >= 8 and s["completeness"] >= 7:
        return "correct", "Accurate and covers the expected key points."
    if s["correctness"] >= 6 and s["completeness"] <= 4:
        return "incomplete", "What is written is largely correct, but important points are missing."
    return "partially_correct", "Shows partial understanding: some key points are covered, others are missing or weak."


def score_breakdown(
    scores: Dict[str, float],
    weights: Dict[str, float],
    max_marks: float,
    llm_verdict: Optional[str] = None,
    *,
    invalid: bool = False,
    off_topic: bool = False,
    copied: bool = False,
) -> dict:
    """Everything needed to explain a score: per-criterion contributions, cap, verdict, marks."""
    max_marks = float(max_marks) if max_marks and max_marks > 0 else 10.0
    if copied:
        scores = {**scores, "originality": 0.0}
    raw_total = weighted_total(scores, weights)
    verdict, reason = decide_verdict(scores, raw_total, llm_verdict,
                                     invalid=invalid, off_topic=off_topic, copied=copied)
    cap = VERDICT_CAPS.get(verdict)
    capped = cap is not None and raw_total > cap
    total = min(raw_total, cap) if capped else raw_total
    total_weight = sum(weights.values())

    rows = []
    for criterion in CRITERIA:
        weight = weights.get(criterion.key, 0)
        score = float(scores.get(criterion.key, 0))
        rows.append({
            "key": criterion.key,
            "label": criterion.label,
            "weight": weight,
            "score": round(score, 2),
            "contribution": round(weight * score / total_weight, 2),  # points out of 10
        })

    marks = total / 10 * max_marks
    return {
        "criteria": rows,
        "formula": "total = Σ (weight × criterion score) ÷ Σ weights; marks = total ÷ 10 × max marks",
        "raw_total": raw_total,
        "cap": {
            "applied": capped,
            "limit": cap,
            "reason": f"{VERDICTS[verdict]} answers are capped at {cap:g}/10." if capped else "",
        },
        "total": round(total, 2),
        "max_marks": max_marks,
        "marks": round(marks, 2),
        "marks_rounded": round(marks * 2) / 2,
        "percentage": round(total * 10, 1),
        "verdict": verdict,
        "verdict_label": VERDICTS[verdict],
        "verdict_reason": reason,
        "llm_verdict": llm_verdict,
    }
