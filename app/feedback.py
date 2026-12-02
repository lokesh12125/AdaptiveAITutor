"""
app/feedback.py
---------------
Assembles the student-facing feedback for one evaluation.

Everything here comes from the evaluation of this specific answer: the
grader's feedback, strengths, weaknesses and improvement steps, the key
points it found covered or missing, and the score breakdown. Nothing is
generic boilerplate; when the grader gives no improvement steps, they are
derived from the missing key points.
"""

from app.scoring import ScoreResult

_OPENINGS = {
    "correct": "Strong answer.",
    "partially_correct": "Partly there.",
    "incomplete": "Correct as far as it goes, but incomplete.",
    "incorrect": "This answer contains significant errors.",
    "irrelevant": "This answer does not address the question.",
    "generic": "This answer is too vague to earn much credit.",
    "copied": "This answer appears to be copied.",
    "invalid": "This is not a valid answer.",
}


def generate_feedback(result: ScoreResult) -> dict:
    missing_points = [kp["point"] for kp in result.key_points if kp.get("status") == "missing"]
    partial_points = [kp["point"] for kp in result.key_points if kp.get("status") == "partial"]

    improvements = list(result.improvements)
    if not improvements:
        improvements = [f"Explain: {p}" for p in missing_points[:3]]
        improvements += [f"Go deeper on: {p}" for p in partial_points[:2]]

    summary = result.feedback.strip() or result.verdict_reason or _OPENINGS.get(result.verdict, "")
    return {
        "summary": summary,
        "headline": _OPENINGS.get(result.verdict, ""),
        "verdict": result.verdict,
        "verdict_label": result.verdict_label,
        "verdict_reason": result.verdict_reason,
        "strengths": list(result.strengths),
        "weaknesses": list(result.weaknesses),
        "missing_concepts": list(result.missing_concepts),
        "missing_points": missing_points,
        "partial_points": partial_points,
        "key_points": list(result.key_points),
        "improvement_tips": improvements,
        "model_answer": result.model_answer,
        "criteria_scores": result.criteria_scores,
        "score_breakdown": result.breakdown,
        "evaluation_method": result.evaluation_method,
        "practice_questions": [f"Explain {p.rstrip('.')} in your own words, with an example." for p in missing_points[:3]],
    }
