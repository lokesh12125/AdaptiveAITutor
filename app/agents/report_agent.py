"""
app/agents/report_agent.py
--------------------------
Report Generation Agent — assembles the final evaluation result returned by
the API and stored in the database.
"""

from app.agents.base import Agent


class ReportAgent(Agent):
    name = "Report Generation Agent"
    icon = "📋"
    description = "Assembling final evaluation report with all scores and feedback"
    critical = True

    def run(self, context: dict) -> dict:
        score_result = context["score_result"]
        llm_result = context.get("llm_result", {})

        report = {
            "question": context.get("question", ""),
            "model_answer": context.get("model_answer", ""),
            "student_answer": context.get("student_answer", ""),
            "rubric": context.get("rubric"),
            "key_points_expected": context.get("key_points") or [],
            "topic": context.get("topic"),
            "difficulty": context.get("difficulty"),
            "max_marks": context.get("max_marks"),
            "collection": context.get("collection"),
            "verdict": score_result.verdict,
            "verdict_label": score_result.verdict_label,
            "marks": score_result.marks,
            "score_breakdown": score_result.breakdown,
            "model_answer_generated": bool(llm_result.get("model_answer")) and not context.get("model_answer"),
            "screening": context.get("screening", {}),
            "scores": score_result.to_dict(),
            "feedback": context.get("feedback", {}),
            "retrieved_references": context.get("retrieved_context", []),
            "concepts": context.get("concepts", {}),
            "integrity": context.get("integrity", {}),
            "llm": {
                "provider": llm_result.get("method"),
                "model": llm_result.get("model"),
                "attempts": llm_result.get("provider_attempts", []),
                "consensus": llm_result.get("consensus", {}),
            },
            "evidence": context.get("evidence", {}),
            "graded_examples_used": len(context.get("graded_examples") or []),
            "warnings": list(llm_result.get("warnings", [])),
        }

        context["report"] = report
        return {"report_ready": True, "sections": len(report)}

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {"report_ready": output.get("report_ready", False)}
