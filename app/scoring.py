"""
app/scoring.py
--------------
Hybrid scoring engine that combines semantic similarity and LLM scores.

Final Score = (0.4 × similarity_score) + (0.6 × llm_score)
"""

from dataclasses import dataclass, field
from typing import Optional


# ─────────────────────────────────────────────
# Weight Configuration
# ─────────────────────────────────────────────

SIMILARITY_WEIGHT = 0.4
LLM_WEIGHT        = 0.6

assert abs(SIMILARITY_WEIGHT + LLM_WEIGHT - 1.0) < 1e-6, "Weights must sum to 1.0"


# ─────────────────────────────────────────────
# Score Result Dataclass
# ─────────────────────────────────────────────

@dataclass
class ScoreResult:
    """Complete scoring result for a single evaluation."""
    similarity_score: float       = 0.0
    llm_score: float              = 0.0
    final_score: float            = 0.0
    grade: str                    = "F"
    missing_concepts: list        = field(default_factory=list)
    strengths: list               = field(default_factory=list)
    criteria_scores: list         = field(default_factory=list)
    rubric_feedback: str          = ""
    feedback: str                 = ""
    evaluation_method: str        = "unknown"
    raw_cosine_similarity: float  = 0.0

    def to_dict(self) -> dict:
        return {
            "similarity_score": self.similarity_score,
            "llm_score": self.llm_score,
            "final_score": self.final_score,
            "grade": self.grade,
            "missing_concepts": self.missing_concepts,
            "strengths": self.strengths,
            "criteria_scores": self.criteria_scores,
            "rubric_feedback": self.rubric_feedback,
            "feedback": self.feedback,
            "evaluation_method": self.evaluation_method,
            "raw_cosine_similarity": self.raw_cosine_similarity,
        }


# ─────────────────────────────────────────────
# Grade Mapping
# ─────────────────────────────────────────────

def score_to_grade(score: float) -> str:
    """Map numeric score [0–10] to letter grade."""
    if score >= 9.0:
        return "A+"
    elif score >= 8.0:
        return "A"
    elif score >= 7.0:
        return "B"
    elif score >= 6.0:
        return "C"
    elif score >= 5.0:
        return "D"
    else:
        return "F"


# ─────────────────────────────────────────────
# Hybrid Score Computation
# ─────────────────────────────────────────────

def compute_hybrid_score(
    similarity_score: float,
    llm_score: float,
    sim_weight: float = SIMILARITY_WEIGHT,
    llm_weight: float = LLM_WEIGHT,
) -> float:
    """
    Compute weighted hybrid score.

    Args:
        similarity_score: Semantic similarity score [0–10].
        llm_score:        LLM evaluation score [0–10].
        sim_weight:       Weight for similarity (default 0.4).
        llm_weight:       Weight for LLM score (default 0.6).

    Returns:
        Final score in [0, 10], rounded to 2 decimal places.
    """
    score = (sim_weight * similarity_score) + (llm_weight * llm_score)
    return round(max(0.0, min(10.0, score)), 2)


def build_score_result(
    similarity_score: float,
    raw_cosine: float,
    llm_result: dict,
) -> ScoreResult:
    """
    Combine similarity and LLM results into a final ScoreResult.

    Args:
        similarity_score: Normalized similarity score [0–10].
        raw_cosine:       Raw cosine similarity value [0–1].
        llm_result:       Dict from llm_module.evaluate_with_llm().

    Returns:
        ScoreResult instance.
    """
    llm_score = float(llm_result.get("score", 5.0))
    final = compute_hybrid_score(similarity_score, llm_score)

    return ScoreResult(
        similarity_score   = similarity_score,
        llm_score          = llm_score,
        final_score        = final,
        grade              = score_to_grade(final),
        missing_concepts   = llm_result.get("missing_concepts", []),
        strengths          = llm_result.get("strengths", []),
        criteria_scores    = llm_result.get("criteria_scores", []),
        rubric_feedback    = llm_result.get("rubric_feedback", ""),
        feedback           = llm_result.get("feedback", ""),
        evaluation_method  = llm_result.get("method", "unknown"),
        raw_cosine_similarity = raw_cosine,
    )


if __name__ == "__main__":
    result = build_score_result(
        similarity_score=7.2,
        raw_cosine=0.82,
        llm_result={
            "score": 8.0,
            "missing_concepts": ["chloroplast"],
            "strengths": ["mentioned sunlight", "mentioned glucose"],
            "feedback": "Good answer, but missing organelle details.",
            "method": "openai",
        },
    )
    print(result.to_dict())
