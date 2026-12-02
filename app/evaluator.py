"""
app/evaluator.py
----------------
Central orchestrator for ExplainGrade-AI.

This module is the SOLE entry point for all evaluations. It delegates
to the AgenticPipeline, which runs 7 specialized agents in sequence:

  1. Integrity Guard   — Screens the answer for attempts to manipulate the grader
  2. Embedding Agent   — Generates sentence-transformer embeddings, computes cosine similarity
  3. Retriever Agent   — Fetches relevant teacher-reference chunks from the chosen collection
  4. Concept Agent     — Extracts keywords, computes concept coverage
  5. Rubric Agent      — LLM evaluation (providers in LLM_PROVIDER_ORDER → keyword fallback)
  6. Feedback Agent    — Final score, integrity report, adaptive feedback
  7. Report Agent      — Assembles the final structured evaluation report

Each agent is a self-contained unit with its own error handling and timing.
The pipeline trace is returned in every response so the frontend can render
the step-by-step execution visualization.
"""

import logging
from typing import Optional

logger = logging.getLogger("ExplainGrade.evaluator")


# ─────────────────────────────────────────────
# Main Evaluation Function
# ─────────────────────────────────────────────

def evaluate_answer(
    question: str,
    model_answer: Optional[str],
    student_answer: str,
    rubric: Optional[str] = None,
    api_key: Optional[str] = None,
    user_id: Optional[str] = None,
    persist: bool = True,
    collection: Optional[str] = None,
    provider: Optional[str] = None,
    samples: Optional[int] = None,
    *,
    key_points: Optional[list] = None,
    topic: Optional[str] = None,
    difficulty: Optional[str] = None,
    max_marks: Optional[float] = None,
    weights: Optional[dict] = None,
    compare_with: Optional[list] = None,
) -> dict:
    """
    Evaluate a student answer with the agentic pipeline.

    Args:
        question:       The question that was asked.
        model_answer:   Reference answer (optional; without it the grader uses
                        its own expertise and writes a model answer).
        student_answer: The student's answer.
        rubric:         Optional teacher notes / marking guidance (free text).
        key_points:     Points a full answer must contain (optional).
        topic:          Subject or topic, e.g. "Operating Systems".
        difficulty:     easy | medium | hard.
        max_marks:      Marks the question is worth (default 10).
        weights:        Rubric criterion weights (default: app.rubric.DEFAULT_WEIGHTS).
        compare_with:   [(id, text)] other students' answers, for the copy check.
        collection:     Reference-document collection to retrieve from.
        provider:       Force one LLM provider (gemini | openai | anthropic).
        samples:        Gradings per answer (default: GRADING_SAMPLES).
        persist:        Save the evaluation to the database.

    Returns:
        The evaluation (scores, verdict, breakdown, feedback, trace), or
        {"error", "error_type"} when the input is invalid or no AI is available.
    """
    error = _validate_inputs(question, model_answer, student_answer, collection, provider,
                             difficulty=difficulty, max_marks=max_marks, weights=weights)
    if error:
        return {"error": error, "error_type": "validation", "pipeline_trace": []}

    from app.agents.pipeline import AgenticPipeline

    return AgenticPipeline().run(
        question=question.strip(),
        model_answer=(model_answer or "").strip(),
        student_answer=student_answer.strip(),
        rubric=rubric,
        api_key=api_key,
        user_id=user_id,
        collection=collection,
        provider=provider,
        persist=persist,
        samples=samples,
        key_points=[str(p).strip() for p in (key_points or []) if str(p).strip()],
        topic=(topic or "").strip() or None,
        difficulty=difficulty,
        max_marks=max_marks,
        weights=weights,
        compare_with=compare_with,
    )


# ─────────────────────────────────────────────
# Batch Evaluation
# ─────────────────────────────────────────────

def evaluate_batch(
    records: list,
    api_key: Optional[str] = None,
    user_id: Optional[str] = None,
    collection: Optional[str] = None,
    provider: Optional[str] = None,
) -> list:
    """
    Evaluate a list of answer records using the Agentic Pipeline.

    Each record runs the full 6-agent pipeline independently.

    Args:
        records: List of dicts with keys: question, model_answer, student_answer.
        api_key: Optional LLM API key.
        user_id: Optional user ID for tracking.

    Returns:
        List of evaluation result dicts.
    """
    results = []
    for i, rec in enumerate(records):
        logger.info("Batch: evaluating record %d/%d", i + 1, len(records))
        result = evaluate_answer(
            question=rec.get("question", ""),
            model_answer=rec.get("model_answer", ""),
            student_answer=rec.get("student_answer", ""),
            rubric=rec.get("rubric"),
            api_key=api_key,
            user_id=user_id,
            collection=rec.get("collection") or collection,
            provider=provider,
        )
        result["id"] = rec.get("id") or i + 1
        result["ground_truth_score"] = rec.get("score")
        results.append(result)
    return results


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _validate_inputs(
    question: str,
    model_answer: Optional[str],
    student_answer: str,
    collection: Optional[str] = None,
    provider: Optional[str] = None,
    *,
    difficulty: Optional[str] = None,
    max_marks: Optional[float] = None,
    weights: Optional[dict] = None,
) -> Optional[str]:
    """Return an error message if the inputs cannot be evaluated, else None."""
    from app.answer_checks import AnswerRejected, validate_length
    from app.llm.providers import PROVIDERS
    from app.rubric import DIFFICULTIES, RubricError, normalize_weights
    from rag.vector_store import InvalidCollectionError, normalize_collection_name

    if not question or len(question.strip()) < 5:
        return "Enter the question (at least 5 characters)."
    try:
        validate_length(student_answer)
    except AnswerRejected as exc:
        return str(exc)
    if model_answer and len(model_answer) > 20000:
        return "The reference answer is too long (limit 20,000 characters)."
    if difficulty and difficulty not in DIFFICULTIES:
        return f"Difficulty must be one of: {', '.join(DIFFICULTIES)}."
    if max_marks is not None and not (0 < float(max_marks) <= 1000):
        return "Marks must be between 0 and 1000."
    try:
        normalize_weights(weights)
    except RubricError as exc:
        return str(exc)
    if provider and provider.strip().lower() not in PROVIDERS:
        return f"Unknown provider '{provider}'. Use one of: {', '.join(PROVIDERS)}."
    if collection:
        try:
            normalize_collection_name(collection)
        except InvalidCollectionError as exc:
            return str(exc)
    return None


if __name__ == "__main__":
    result = evaluate_answer(
        question="What is photosynthesis?",
        model_answer=(
            "Photosynthesis is the process by which green plants convert "
            "light energy into glucose using CO2 and water, releasing oxygen."
        ),
        student_answer="Photosynthesis is how plants make food using sunlight and CO2.",
    )
    import json
    print(json.dumps(result, indent=2, default=str))
