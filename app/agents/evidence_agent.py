"""
app/agents/evidence_agent.py
----------------------------
Evidence Verification Agent — checks that every quote the grader cites as
evidence actually appears in the student answer (see app/evidence.py).
"""

from app.agents.base import Agent


class EvidenceVerificationAgent(Agent):
    name = "Evidence Verification Agent"
    icon = "🔎"
    description = "Checking that quoted evidence really appears in the student answer"

    def run(self, context: dict) -> dict:
        from app.evidence import verify_evidence

        llm_result = context["llm_result"]
        summary = verify_evidence(
            context.get("student_answer", ""),
            llm_result.get("criteria_scores", []),
            llm_result.get("method", "unknown"),
        )
        context["evidence"] = summary
        return summary

    def _get_metadata(self, context: dict, output: dict) -> dict:
        if not output.get("applicable"):
            return {"checked": "n/a (keyword grading)"}
        return {
            "verified": output.get("verified", 0) + output.get("approximate", 0),
            "not_found": output.get("not_found", 0),
            "unsupported": len(output.get("unsupported_criteria", [])),
        }
