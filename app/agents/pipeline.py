"""
app/agents/pipeline.py
----------------------
Agentic Pipeline orchestrator — runs the agents in order, collects the trace,
and produces the final evaluation result.

If a critical agent fails, the pipeline stops and returns an error instead of
inventing a score from incomplete data (the previous behaviour silently
substituted an LLM score of 5.0).
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from app import embedding
from app.agents.base import Agent
from app.agents.concept_agent import ConceptExtractionAgent
from app.agents.evidence_agent import EvidenceVerificationAgent
from app.agents.examples_agent import TeacherExamplesAgent
from app.agents.feedback_agent import FeedbackAgent
from app.agents.integrity_agent import IntegrityGuardAgent
from app.agents.report_agent import ReportAgent
from app.agents.retriever_agent import RetrieverAgent
from app.agents.rubric_agent import RubricEvaluationAgent
from app.similarity import cosine_similarity, similarity_to_score

logger = logging.getLogger("ExplainGrade.pipeline")


class EmbeddingAgent(Agent):
    """Embeds model and student answers and computes their cosine similarity."""

    name = "Embedding Agent"
    icon = "🧮"
    description = "Generating dense vector embeddings using sentence-transformers"
    critical = True

    def run(self, context: dict) -> dict:
        from config import get_settings

        settings = get_settings()
        student_emb = embedding.get_embedding(context.get("student_answer", ""))
        question_cos = cosine_similarity(embedding.get_embedding(context.get("question", "")), student_emb)
        reference = (context.get("model_answer") or "").strip()
        reference_cos = cosine_similarity(embedding.get_embedding(reference), student_emb) if reference else None

        raw_cosine = reference_cos if reference_cos is not None else question_cos
        relevance = max(question_cos, reference_cos if reference_cos is not None else -1.0)
        context["raw_cosine"] = raw_cosine
        context["similarity_score"] = similarity_to_score(raw_cosine)
        context["relevance_cosine"] = relevance
        context["off_topic_hard"] = relevance < settings.offtopic_hard_threshold
        context["off_topic_soft"] = relevance < settings.offtopic_soft_threshold

        return {
            "raw_cosine": round(raw_cosine, 4),
            "similarity_score": context["similarity_score"],
            "relevance_cosine": round(relevance, 4),
            "off_topic": bool(context["off_topic_hard"]),
            "model": embedding.get_model_name(),
            "dimension": int(student_emb.shape[0]),
        }

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {
            "similarity_score": output.get("similarity_score"),
            "relevance": output.get("relevance_cosine"),
            "off_topic": output.get("off_topic"),
        }


class ScreeningAgent(Agent):
    """Flags answers that are not meaningful text or are copied from the reference."""

    name = "Answer Screening Agent"
    icon = "🧹"
    description = "Checking for invalid, off-topic and copied answers"

    def run(self, context: dict) -> dict:
        from app.answer_checks import screen_answer

        result = screen_answer(context.get("student_answer", ""), context.get("model_answer"),
                               peers=context.get("compare_with"))
        context["screening"] = result.to_dict()
        return context["screening"]

    def _get_metadata(self, context: dict, output: dict) -> dict:
        return {"invalid": output.get("invalid"), "copied": output.get("copied"),
                "off_topic": bool(context.get("off_topic_hard"))}


class AgenticPipeline:
    """
    Agent execution order:
      1. Integrity Guard Agent — screen the answer for grader manipulation
      2. Embedding Agent — semantic similarity and the off-topic signal
      3. Answer Screening Agent — invalid (gibberish) and copied answers
      3. Retriever Agent — teacher reference context from the chosen collection
      4. Teacher Examples Agent — teacher-graded answers to the same question
      5. Concept Extraction Agent — concept coverage
      6. Rubric Evaluation Agent — LLM scoring, several gradings merged
      7. Evidence Verification Agent — check quoted evidence exists
      8. Feedback Agent — final score, confidence, review flags, feedback
      9. Report Agent — assemble the result
    """

    def __init__(self) -> None:
        self.agents: list = [
            IntegrityGuardAgent(),
            EmbeddingAgent(),
            ScreeningAgent(),
            RetrieverAgent(),
            TeacherExamplesAgent(),
            ConceptExtractionAgent(),
            RubricEvaluationAgent(),
            EvidenceVerificationAgent(),
            FeedbackAgent(),
            ReportAgent(),
        ]

    def run(
        self,
        question: str,
        model_answer: str,
        student_answer: str,
        rubric: Optional[str] = None,
        api_key: Optional[str] = None,
        user_id: Optional[str] = None,
        collection: Optional[str] = None,
        provider: Optional[str] = None,
        persist: bool = True,
        samples: Optional[int] = None,
        *,
        key_points: Optional[list] = None,
        topic: Optional[str] = None,
        difficulty: Optional[str] = None,
        max_marks: Optional[float] = None,
        weights: Optional[dict] = None,
        compare_with: Optional[list] = None,
    ) -> dict:
        pipeline_start = time.perf_counter()
        context = {
            "question": question,
            "model_answer": model_answer,
            "student_answer": student_answer,
            "rubric": rubric,
            "api_key": api_key,
            "provider": provider,
            "user_id": user_id,
            "collection": collection,
            "samples": samples,
            "key_points": key_points or [],
            "topic": topic,
            "difficulty": difficulty,
            "max_marks": max_marks or 10.0,
            "weights": weights,
            "compare_with": compare_with or [],
        }

        agent_trace: list = []
        extra_warnings: list = []
        for agent in self.agents:
            result = agent.execute(context)
            agent_trace.append(result.to_dict())

            if result.status != "failed":
                continue
            if agent.critical:
                error_type = _classify_error(result.exception)
                # "AI unavailable" messages are written for users; other
                # failures keep the agent name to help with debugging.
                message = result.error if error_type.startswith("llm_") else f"{agent.name} failed: {result.error}"
                return {
                    "error": message,
                    "error_type": error_type,
                    "pipeline_trace": agent_trace,
                    "processing_time_ms": _elapsed_ms(pipeline_start),
                }
            if isinstance(agent, RetrieverAgent):
                extra_warnings.append(
                    "Reference retrieval failed, so the answer was graded without teacher documents."
                )
            elif isinstance(agent, EvidenceVerificationAgent):
                extra_warnings.append("Evidence quotes could not be checked for this answer.")

        final_result = dict(context["report"])
        final_result["warnings"] = final_result.get("warnings", []) + extra_warnings
        final_result["pipeline_trace"] = agent_trace
        final_result["processing_time_ms"] = _elapsed_ms(pipeline_start)

        if persist:
            final_result["evaluation_id"] = persist_evaluation(final_result, user_id=user_id)

        return final_result


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def _classify_error(exc: Optional[BaseException]) -> str:
    from app.llm import LLMUnavailableError

    if isinstance(exc, LLMUnavailableError):
        return "llm_unavailable" if exc.configured else "llm_not_configured"
    if isinstance(exc, ValueError):
        return "validation"
    return "pipeline"


def persist_evaluation(result: dict, user_id: Optional[str] = None, **links) -> Optional[str]:
    """
    Save an evaluation to the database. Returns its id, or None on failure.

    `links` may set submission_id / exam_question_id for answers in an exam.
    """
    try:
        from database.repository import Repository

        scores = result.get("scores", {})
        integrity = result.get("integrity", {})
        evaluation = Repository.save_evaluation({
            "user_id": user_id,
            "question": result.get("question", ""),
            "model_answer": result.get("model_answer", ""),
            "student_answer": result.get("student_answer", ""),
            "rubric": result.get("rubric"),
            "collection": result.get("collection"),
            "similarity_score": scores.get("similarity_score"),
            "llm_score": scores.get("llm_score"),
            "final_score": scores.get("final_score"),
            "confidence_score": scores.get("confidence_score"),
            "grade": scores.get("grade"),
            "concept_coverage": scores.get("concept_coverage"),
            "evaluation_method": scores.get("evaluation_method"),
            "processing_time_ms": result.get("processing_time_ms"),
            "needs_review": integrity.get("needs_review", False),
            "integrity": integrity,
            "verdict": result.get("verdict"),
            "topic": result.get("topic"),
            "difficulty": result.get("difficulty"),
            "max_marks": result.get("max_marks"),
            "status": "completed",
            "scores": scores,
            "feedback": result.get("feedback"),
            "concepts": result.get("concepts"),
            "pipeline_trace": result.get("pipeline_trace"),
            "retrieved_references": result.get("retrieved_references"),
            **links,
        })
        return evaluation.id
    except Exception as exc:
        logger.error("Could not persist evaluation: %s", exc)
        return None
