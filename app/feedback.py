"""
app/feedback.py
---------------
Generates structured, human-readable feedback from evaluation results.
Combines missing concepts, strengths, and improvement tips.
"""

from app.scoring import ScoreResult


# ─────────────────────────────────────────────
# Score-Based Tone Selectors
# ─────────────────────────────────────────────

def _get_opening(score: float) -> str:
    """Return an opening sentence based on the score."""
    if score >= 9.0:
        return "🏆 Outstanding work! Your answer demonstrates excellent understanding of the topic."
    elif score >= 7.5:
        return "✅ Good answer! You've covered most of the key concepts effectively."
    elif score >= 6.0:
        return "📝 Decent attempt. Your answer shows partial understanding but needs improvement."
    elif score >= 4.0:
        return "⚠️ Basic understanding shown, but several important concepts are missing."
    else:
        return "❌ Your answer needs significant improvement. Please review the topic carefully."


def _get_improvement_tips(score: float, missing: list) -> list:
    """Generate targeted improvement tips."""
    tips = []

    if score < 5.0:
        tips.append("Re-read the textbook/notes on this topic thoroughly.")
        tips.append("Try to understand the core definition before adding details.")

    if missing:
        tips.append(f"Make sure to include key concepts such as: {', '.join(missing[:3])}.")

    if score < 8.0:
        tips.append("Use technical terminology specific to the subject.")
        tips.append("Support your points with examples or formulas where applicable.")

    if score < 6.0:
        tips.append("Structure your answer clearly: definition → explanation → example.")

    return tips


# ─────────────────────────────────────────────
# Main Feedback Builder
# ─────────────────────────────────────────────

def generate_feedback(result: ScoreResult) -> dict:
    """
    Generate a comprehensive feedback dictionary from a ScoreResult.

    Returns:
        dict with keys:
          - summary: one-paragraph overview
          - strengths: bullet list of positives
          - missing_concepts: list of absent concepts
          - improvement_tips: list of actionable suggestions
          - score_breakdown: dict of component scores
    """
    opening = _get_opening(result.final_score)

    # Strengths
    strengths = result.strengths if result.strengths else ["Some relevant content was present."]

    # Missing concepts
    missing = result.missing_concepts if result.missing_concepts else []

    # Improvement tips
    tips = _get_improvement_tips(result.final_score, missing)

    # Score breakdown
    score_breakdown = {
        "Similarity Score": f"{result.similarity_score:.1f} / 10",
        "LLM Score":        f"{result.llm_score:.1f} / 10",
        "Final Score":      f"{result.final_score:.1f} / 10",
        "Grade":            result.grade,
    }

    # LLM-generated feedback (if available)
    llm_feedback = result.feedback if result.feedback else ""
    rubric_feedback = result.rubric_feedback if result.rubric_feedback else ""

    # Build summary paragraph
    summary_parts = [opening]
    if rubric_feedback:
        summary_parts.append(rubric_feedback)
    if llm_feedback:
        summary_parts.append(llm_feedback)

    summary = " ".join(summary_parts)

    return {
        "summary": summary,
        "strengths": strengths,
        "missing_concepts": missing,
        "criteria_scores": result.criteria_scores,
        "improvement_tips": tips,
        "score_breakdown": score_breakdown,
        "evaluation_method": result.evaluation_method,
    }


def format_feedback_text(feedback: dict) -> str:
    """
    Format the feedback dict as readable plain text (for CLI/API output).
    """
    lines = [
        "=" * 60,
        "📊 EVALUATION FEEDBACK",
        "=" * 60,
        "",
        feedback["summary"],
        "",
        "✅ STRENGTHS:",
    ]
    for s in feedback["strengths"]:
        lines.append(f"  • {s}")

    if feedback["missing_concepts"]:
        lines += ["", "🔍 MISSING CONCEPTS:"]
        for m in feedback["missing_concepts"]:
            lines.append(f"  • {m}")

    if feedback["improvement_tips"]:
        lines += ["", "💡 IMPROVEMENT TIPS:"]
        for t in feedback["improvement_tips"]:
            lines.append(f"  → {t}")

    lines += [
        "",
        "📈 SCORE BREAKDOWN:",
    ]
    for k, v in feedback["score_breakdown"].items():
        lines.append(f"  {k}: {v}")

    lines += [
        "",
        f"  Evaluation Method: {feedback.get('evaluation_method', 'N/A')}",
        "=" * 60,
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    from app.scoring import ScoreResult
    mock_result = ScoreResult(
        similarity_score=7.2,
        llm_score=8.0,
        final_score=7.68,
        grade="B",
        missing_concepts=["chloroplast", "ATP"],
        strengths=["Mentioned sunlight", "Mentioned glucose"],
        feedback="Good answer but missing organelle and energy details.",
        evaluation_method="openai",
        raw_cosine_similarity=0.82,
    )
    fb = generate_feedback(mock_result)
    print(format_feedback_text(fb))
