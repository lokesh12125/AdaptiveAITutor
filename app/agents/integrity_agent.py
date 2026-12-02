"""
app/agents/integrity_agent.py
-----------------------------
Integrity Guard Agent — scans the student answer for text that tries to steer
the grader (prompt injection) before any model sees it.
"""

from app.agents.base import Agent
from app.integrity import scan_for_manipulation


class IntegrityGuardAgent(Agent):
    name = "Integrity Guard Agent"
    icon = "🛡️"
    description = "Screening the student answer for attempts to manipulate the grader"

    def run(self, context: dict) -> dict:
        matches = scan_for_manipulation(context.get("student_answer", ""))
        context["integrity_matches"] = matches
        return {"suspicious_patterns": len(matches), "matches": matches}

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {"suspicious_patterns": output.get("suspicious_patterns", 0)}
