"""
app/agents/rubric_agent.py
--------------------------
Rubric Evaluation Agent — grades the answer with an LLM (structured,
rubric-aware criterion scores), or the keyword fallback when no LLM is available.
"""

from app.agents.base import Agent


class RubricEvaluationAgent(Agent):
    name = "Rubric Evaluation Agent"
    icon = "📏"
    description = "Evaluating answer using AI with rubric-aware criterion scoring"
    critical = True

    def run(self, context: dict) -> dict:
        from app.llm import evaluate_with_llm

        screening = context.get("screening") or {}
        if screening.get("invalid") or context.get("off_topic_hard"):
            llm_result = _screened_out(context, screening)
            context["llm_result"] = llm_result
            return {"method": "screening", "model": None, "llm_score": 0.0, "criteria_count": 7,
                    "manipulation_detected": False, "consensus": llm_result["consensus"],
                    "provider_attempts": []}

        llm_result = evaluate_with_llm(
            context.get("question", ""),
            context.get("model_answer", ""),
            context.get("student_answer", ""),
            rubric=context.get("rubric"),
            retrieved_context=context.get("retrieved_context", []),
            api_key=context.get("api_key"),
            provider=context.get("provider"),
            graded_examples=context.get("graded_examples") or None,
            samples=context.get("samples"),
            key_points=context.get("key_points"),
            topic=context.get("topic"),
            difficulty=context.get("difficulty"),
            max_marks=context.get("max_marks"),
            weights=context.get("weights"),
            relevance_warning=bool(context.get("off_topic_soft")),
        )

        context["llm_result"] = llm_result
        return {
            "method": llm_result.get("method", "unknown"),
            "model": llm_result.get("model"),
            "llm_score": llm_result.get("score"),
            "criteria_count": len(llm_result.get("criteria_scores", [])),
            "manipulation_detected": llm_result.get("manipulation_detected", False),
            "consensus": llm_result.get("consensus", {}),
            "provider_attempts": llm_result.get("provider_attempts", []),
        }

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {
            "method": output.get("method", "unknown"),
            "model": output.get("model"),
            "llm_score": output.get("llm_score"),
            "criteria_count": output.get("criteria_count", 0),
            "samples": (output.get("consensus") or {}).get("samples", 1),
            "spread": (output.get("consensus") or {}).get("spread"),
        }


def _screened_out(context: dict, screening: dict) -> dict:
    """Result for answers rejected by screening: every criterion 0, with the stated reason."""
    from app.llm.consensus import single_sample_consensus
    from app.rubric import CRITERIA, normalize_weights

    weights = normalize_weights(context.get("weights"))
    if screening.get("invalid"):
        reason = screening.get("invalid_reason") or "The answer is not meaningful text."
        verdict = "invalid"
    else:
        reason = (f"The answer's meaning is unrelated to the question "
                  f"(similarity {context.get('relevance_cosine', 0):.2f}).")
        verdict = "irrelevant"
    criteria = [
        {"key": c.key, "criterion": c.label, "weight": weights[c.key], "score": 0.0,
         "max_score": 10.0, "evidence": "", "reason": reason}
        for c in CRITERIA
    ]
    points = [{"point": str(p), "status": "missing", "evidence": ""} for p in context.get("key_points") or []]
    return {
        "score": 0.0,
        "criteria_scores": criteria,
        "key_points": points,
        "missing_concepts": [p["point"] for p in points],
        "llm_verdict": verdict,
        "verdict_reason": reason,
        "rubric_feedback": reason,
        "strengths": [],
        "weaknesses": [reason],
        "improvements": ["Answer the question that was asked, in full sentences."],
        "feedback": f"{reason} No AI grading was needed to decide this.",
        "model_answer": "",
        "manipulation_detected": False,
        "manipulation_note": "",
        "method": "screening",
        "model": None,
        "provider_attempts": [],
        "warnings": [],
        "weights": weights,
        "consensus": single_sample_consensus(0.0),
    }
