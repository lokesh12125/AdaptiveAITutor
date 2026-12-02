"""
app/agents/concept_agent.py
---------------------------
Concept Extraction Agent — extracts keywords, topics, and computes concept coverage.
"""

from app.agents.base import Agent, SkipAgent
from utils.preprocessing import preprocess


class ConceptExtractionAgent(Agent):
    name = "Concept Extraction Agent"
    icon = "🧬"
    description = "Extracting keywords, entities, and computing concept coverage"

    def run(self, context: dict) -> dict:
        # Reference = model answer plus the teacher's key points (either may be missing).
        model_answer = " ".join([context.get("model_answer") or ""] + list(context.get("key_points") or []))
        student_answer = context.get("student_answer", "")
        if not model_answer.strip():
            raise SkipAgent("No reference answer or key points to compare with.")

        # Extract key concepts from both answers
        model_tokens = set(preprocess(model_answer).split())
        student_tokens = set(preprocess(student_answer).split())

        # Filter to meaningful tokens (length > 3)
        model_concepts = {t for t in model_tokens if len(t) > 3}
        student_concepts = {t for t in student_tokens if len(t) > 3}

        matched = model_concepts & student_concepts
        missing = model_concepts - student_concepts
        extra = student_concepts - model_concepts

        coverage = len(matched) / len(model_concepts) if model_concepts else 0.0

        concepts = {
            "model_concepts": sorted(model_concepts),
            "student_concepts": sorted(student_concepts),
            "matched_concepts": sorted(matched),
            "missing_concepts": sorted(missing),
            "extra_concepts": sorted(extra),
            "concept_coverage": round(coverage, 3),
            "total_model_concepts": len(model_concepts),
            "total_student_concepts": len(student_concepts),
        }

        context["concepts"] = concepts
        return concepts

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {
            "matched": len(output.get("matched_concepts", [])),
            "missing": len(output.get("missing_concepts", [])),
            "coverage": output.get("concept_coverage", 0),
        }
