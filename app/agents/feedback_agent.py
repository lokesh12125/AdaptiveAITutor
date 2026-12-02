"""
app/agents/feedback_agent.py
----------------------------
Feedback Agent — combines similarity, LLM and concept signals into the final
score, builds the integrity report, and generates adaptive feedback.
"""

from app.agents.base import Agent


class FeedbackAgent(Agent):
    name = "Feedback Agent"
    icon = "💬"
    description = "Scoring, integrity review, and adaptive feedback generation"
    critical = True

    def run(self, context: dict) -> dict:
        from app.feedback import generate_feedback
        from app.integrity import build_integrity_report
        from app.scoring import build_score_result
        from config import get_settings

        llm_result = context["llm_result"]
        evidence = context.get("evidence") or {}
        integrity = build_integrity_report(
            heuristic_matches=context.get("integrity_matches", []),
            llm_flagged=bool(llm_result.get("manipulation_detected")),
            llm_note=llm_result.get("manipulation_note", ""),
            evaluation_method=llm_result.get("method", "unknown"),
            consensus=llm_result.get("consensus"),
            evidence=evidence,
            spread_threshold=get_settings().review_spread_threshold,
            screening=context.get("screening"),
        )

        score_result = build_score_result(
            similarity_score=context["similarity_score"],
            raw_cosine=context["raw_cosine"],
            llm_result=llm_result,
            question=context.get("question", ""),
            concept_coverage=context.get("concepts", {}).get("concept_coverage"),
            manipulation_suspected=integrity["manipulation_suspected"],
            evidence_rate=evidence.get("verification_rate"),
            max_marks=context.get("max_marks"),
            screening=context.get("screening"),
            off_topic=bool(context.get("off_topic_hard")),
        )
        feedback = generate_feedback(score_result)

        context["integrity"] = integrity
        context["score_result"] = score_result
        context["feedback"] = feedback

        return {
            "final_score": score_result.final_score,
            "grade": score_result.grade,
            "confidence": score_result.confidence_score,
            "concept_coverage": score_result.concept_coverage,
            "bloom_level": score_result.bloom_name,
            "needs_review": integrity["needs_review"],
            "verdict": score_result.verdict,
            "marks": score_result.marks,
        }

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {
            "final_score": output.get("final_score"),
            "verdict": output.get("verdict"),
            "confidence": output.get("confidence"),
            "needs_review": output.get("needs_review"),
        }
