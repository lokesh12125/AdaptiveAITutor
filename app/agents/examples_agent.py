"""
app/agents/examples_agent.py
----------------------------
Teacher Examples Agent — finds answers to the same question that a teacher has
already approved or corrected, so the grader can match that teacher's standard.
"""

from app.agents.base import Agent, SkipAgent


class TeacherExamplesAgent(Agent):
    name = "Teacher Examples Agent"
    icon = "🧑‍🏫"
    description = "Loading teacher-graded answers to the same question as calibration examples"

    def run(self, context: dict) -> dict:
        from config import get_settings
        from database.repository import Repository

        context["graded_examples"] = []
        limit = get_settings().few_shot_examples
        if limit <= 0:
            raise SkipAgent("Teacher examples are disabled (FEW_SHOT_EXAMPLES=0).")

        examples = Repository.get_teacher_examples(context.get("question", ""), limit=limit)
        if not examples:
            raise SkipAgent("No teacher-reviewed answers to this question yet.")

        context["graded_examples"] = examples
        return {
            "examples_used": len(examples),
            "teacher_scores": [e["teacher_score"] for e in examples],
        }

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {"examples_used": output.get("examples_used", 0)}
