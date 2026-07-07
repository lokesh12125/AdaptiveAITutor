"""
app/evaluator.py
----------------
Central orchestrator that ties together:
  - Preprocessing
  - Embedding generation
  - Semantic similarity
  - FAISS retrieval
  - LLM evaluation
  - Hybrid scoring
  - Feedback generation
"""

from app.embedding import get_embedding
from app.similarity import cosine_similarity, similarity_to_score, get_shared_index
from app.llm_module import evaluate_with_llm
from app.scoring import build_score_result, ScoreResult
from app.feedback import generate_feedback
from utils.preprocessing import preprocess_for_embedding
from typing import Optional


# ─────────────────────────────────────────────
# Main Evaluation Function
# ─────────────────────────────────────────────

def evaluate_answer(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    api_key: Optional[str] = None,
) -> dict:
    """
    Full evaluation pipeline.

    Steps:
      1. Validate inputs
      2. Generate embeddings for model and student answers
      3. Compute cosine similarity → normalize to score
      4. LLM-based evaluation
      5. Compute hybrid final score
      6. Generate structured feedback
      7. FAISS: store/retrieve reference answers

    Args:
        question:       The exam question.
        model_answer:   The reference/ideal answer.
        student_answer: The student's submitted answer.
        api_key:        Optional OpenAI API key.

    Returns:
        Complete evaluation dict.
    """

    # ── 1. Input validation ──────────────────
    errors = _validate_inputs(question, model_answer, student_answer)
    if errors:
        return {"error": errors}

    # ── 2. Generate embeddings ───────────────
    model_emb   = get_embedding(model_answer)
    student_emb = get_embedding(student_answer)

    # ── 3. Cosine similarity ─────────────────
    raw_cosine      = cosine_similarity(model_emb, student_emb)
    similarity_score = similarity_to_score(raw_cosine)   # 0–10

    # ── 4. FAISS retrieval (reference context) ─
    faiss_index = get_shared_index()
    # Add model answer to index if not already indexed
    faiss_index.add_documents([model_answer])
    retrieved = faiss_index.search(student_answer, top_k=2)

    # ── 5. LLM evaluation ────────────────────
    llm_result = evaluate_with_llm(
        question,
        model_answer,
        student_answer,
        rubric=rubric,
        retrieved_context=retrieved,
        api_key=api_key,
    )

    # ── 6. Hybrid scoring ────────────────────
    score_result: ScoreResult = build_score_result(
        similarity_score=similarity_score,
        raw_cosine=raw_cosine,
        llm_result=llm_result,
    )

    # ── 7. Feedback generation ───────────────
    feedback = generate_feedback(score_result)

    # ── 8. Assemble full response ─────────────
    return {
        "question":           question,
        "model_answer":       model_answer,
        "student_answer":     student_answer,
        "rubric":             rubric,
        "scores":             score_result.to_dict(),
        "feedback":           feedback,
        "retrieved_references": retrieved,
    }


# ─────────────────────────────────────────────
# Batch Evaluation
# ─────────────────────────────────────────────

def evaluate_batch(records: list, api_key: Optional[str] = None) -> list:
    """
    Evaluate a list of answer records.

    Args:
        records: List of dicts with keys: question, model_answer, student_answer.
        api_key: Optional OpenAI API key.

    Returns:
        List of evaluation results.
    """
    results = []
    for i, rec in enumerate(records):
        print(f"[Evaluator] Processing record {i + 1}/{len(records)}")
        result = evaluate_answer(
            question=rec.get("question", ""),
            model_answer=rec.get("model_answer", ""),
            student_answer=rec.get("student_answer", ""),
            rubric=rec.get("rubric"),
            api_key=api_key,
        )
        result["id"] = rec.get("id", i + 1)
        result["ground_truth_score"] = rec.get("score")
        results.append(result)
    return results


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _validate_inputs(question: str, model_answer: str, student_answer: str) -> Optional[str]:
    """Return an error string if inputs are invalid, else None."""
    if not question or not question.strip():
        return "Question cannot be empty."
    if not model_answer or not model_answer.strip():
        return "Model answer cannot be empty."
    if not student_answer or not student_answer.strip():
        return "Student answer cannot be empty."
    if len(student_answer.strip()) < 5:
        return "Student answer is too short to evaluate."
    return None


if __name__ == "__main__":
    result = evaluate_answer(
        question="What is photosynthesis?",
        model_answer="Photosynthesis is the process by which green plants convert light energy into glucose using CO2 and water, releasing oxygen.",
        student_answer="Photosynthesis is how plants make food using sunlight and CO2.",
    )
    import json
    print(json.dumps(result, indent=2))
