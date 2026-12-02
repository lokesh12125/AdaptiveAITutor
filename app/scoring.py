"""
app/scoring.py
--------------
Hybrid scoring engine that combines semantic similarity and LLM scores.

Final Score = (w_sim × similarity_score) + (w_llm × llm_score)
where the weights come from SIMILARITY_WEIGHT / LLM_WEIGHT in settings
(default 0.4 / 0.6, normalised to sum to 1).

Enterprise additions:
  - Confidence score estimation
  - Concept coverage calculation
  - Bloom's taxonomy level detection
  - Pipeline execution trace
"""

from dataclasses import dataclass, field
from typing import Optional


def _configured_weights() -> tuple:
    from config import get_settings

    return get_settings().scoring_weights


# ─────────────────────────────────────────────
# Bloom's Taxonomy Mapping
# ─────────────────────────────────────────────

BLOOM_LEVELS = {
    1: {"name": "Remember", "description": "Recall facts and basic concepts", "color": "#94A3B8"},
    2: {"name": "Understand", "description": "Explain ideas or concepts", "color": "#60A5FA"},
    3: {"name": "Apply", "description": "Use information in new situations", "color": "#34D399"},
    4: {"name": "Analyze", "description": "Draw connections among ideas", "color": "#FBBF24"},
    5: {"name": "Evaluate", "description": "Justify a stand or decision", "color": "#F97316"},
    6: {"name": "Create", "description": "Produce new or original work", "color": "#EF4444"},
}

BLOOM_KEYWORDS = {
    1: {"define", "list", "name", "state", "identify", "recall", "describe", "label", "match", "select"},
    2: {"explain", "summarize", "interpret", "classify", "discuss", "compare", "contrast", "illustrate", "paraphrase"},
    3: {"apply", "demonstrate", "solve", "use", "implement", "calculate", "execute", "compute", "show"},
    4: {"analyze", "differentiate", "examine", "organize", "distinguish", "investigate", "relate", "categorize"},
    5: {"evaluate", "justify", "assess", "argue", "defend", "critique", "judge", "support", "recommend"},
    6: {"create", "design", "develop", "construct", "produce", "formulate", "compose", "propose", "plan"},
}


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

    # Enterprise additions
    confidence_score: float       = 0.0
    concept_coverage: float       = 0.0
    bloom_level: int              = 1
    bloom_name: str               = "Remember"
    evaluation_trace: list        = field(default_factory=list)
    model: Optional[str]          = None
    weights: dict                 = field(default_factory=dict)
    confidence_factors: dict      = field(default_factory=dict)
    calibration: dict             = field(default_factory=dict)
    # Rubric evaluation (placement-prep upgrade)
    verdict: str                  = "partially_correct"
    verdict_label: str            = "Partially correct"
    verdict_reason: str           = ""
    breakdown: dict               = field(default_factory=dict)
    key_points: list              = field(default_factory=list)
    weaknesses: list              = field(default_factory=list)
    improvements: list            = field(default_factory=list)
    model_answer: str             = ""
    max_marks: float              = 10.0
    marks: float                  = 0.0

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
            "confidence_score": self.confidence_score,
            "concept_coverage": self.concept_coverage,
            "bloom_level": self.bloom_level,
            "bloom_name": self.bloom_name,
            "model": self.model,
            "weights": self.weights,
            "confidence_factors": self.confidence_factors,
            "calibration": self.calibration,
            "verdict": self.verdict,
            "verdict_label": self.verdict_label,
            "verdict_reason": self.verdict_reason,
            "breakdown": self.breakdown,
            "key_points": self.key_points,
            "max_marks": self.max_marks,
            "marks": self.marks,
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
# Confidence Score Estimation
# ─────────────────────────────────────────────

_CONFIDENCE_WEIGHTS = {
    "sample_agreement": 0.50,
    "evidence_verified": 0.30,
    "method_reliability": 0.20,
}
# Without several gradings to compare, confidence cannot be measured well.
_SINGLE_GRADING_CAP = 0.75
_METHOD_RELIABILITY = {"gemini": 0.9, "openai": 0.9, "anthropic": 0.9, "rule-based": 0.35}


def estimate_confidence(
    similarity_score: float,
    llm_score: float,
    evaluation_method: str,
    sample_agreement: Optional[float] = None,
    evidence_rate: Optional[float] = None,
    manipulation_suspected: bool = False,
) -> tuple:
    """
    Estimate how much the score can be trusted, from measurable signals:

      sample_agreement          how closely independent gradings agreed
                                (only with GRADING_SAMPLES >= 2)
      evidence_verified         share of quoted evidence found in the answer
      method_reliability        LLM grading vs keyword estimate

    Unavailable signals are left out and the remaining weights renormalised.
    A single grading is capped at 0.75; a suspected manipulation attempt at 0.5.

    Returns:
        (confidence in [0, 1], {signal: value or None})
    """
    factors = {
        "sample_agreement": sample_agreement,
        "evidence_verified": evidence_rate,
        "method_reliability": _METHOD_RELIABILITY.get(evaluation_method, 0.5),
    }
    available = {k: v for k, v in factors.items() if v is not None}
    total_weight = sum(_CONFIDENCE_WEIGHTS[k] for k in available)
    confidence = sum(_CONFIDENCE_WEIGHTS[k] * v for k, v in available.items()) / total_weight

    if sample_agreement is None:
        confidence = min(confidence, _SINGLE_GRADING_CAP)
    if manipulation_suspected:
        confidence = min(confidence, 0.5)
    return round(max(0.0, min(1.0, confidence)), 3), factors


# ─────────────────────────────────────────────
# Concept Coverage Calculation
# ─────────────────────────────────────────────

def calculate_concept_coverage(
    strengths: list,
    missing_concepts: list,
) -> float:
    """
    Estimate concept coverage as the fraction of identified concepts
    that the student addressed.

    Returns a value in [0, 1].
    """
    total = len(strengths) + len(missing_concepts)
    if total == 0:
        return 0.5  # Unknown — return neutral
    return round(len(strengths) / total, 3)


# ─────────────────────────────────────────────
# Bloom's Taxonomy Detection
# ─────────────────────────────────────────────

def detect_bloom_level(question: str) -> tuple[int, str]:
    """
    Detect the Bloom's taxonomy level of a question based on keyword matching.

    Returns:
        (level_number, level_name) e.g., (3, "Apply")
    """
    question_lower = question.lower()
    question_words = set(question_lower.split())

    best_level = 1
    best_count = 0

    for level, keywords in sorted(BLOOM_KEYWORDS.items(), reverse=True):
        match_count = len(question_words & keywords)
        if match_count > best_count:
            best_count = match_count
            best_level = level

    level_info = BLOOM_LEVELS.get(best_level, BLOOM_LEVELS[1])
    return best_level, level_info["name"]


# ─────────────────────────────────────────────
# Hybrid Score Computation
# ─────────────────────────────────────────────

def compute_hybrid_score(
    similarity_score: float,
    llm_score: float,
    sim_weight: Optional[float] = None,
    llm_weight: Optional[float] = None,
) -> float:
    """
    Compute weighted hybrid score.

    Args:
        similarity_score: Semantic similarity score [0–10].
        llm_score:        LLM evaluation score [0–10].
        sim_weight:       Weight for similarity (default: settings).
        llm_weight:       Weight for LLM score (default: settings).

    Returns:
        Final score in [0, 10], rounded to 2 decimal places.
    """
    if sim_weight is None or llm_weight is None:
        sim_weight, llm_weight = _configured_weights()
    score = (sim_weight * similarity_score) + (llm_weight * llm_score)
    return round(max(0.0, min(10.0, score)), 2)


def build_score_result(
    similarity_score: float,
    raw_cosine: float,
    llm_result: dict,
    question: str = "",
    concept_coverage: Optional[float] = None,
    manipulation_suspected: bool = False,
    evidence_rate: Optional[float] = None,
    *,
    max_marks: Optional[float] = None,
    screening: Optional[dict] = None,
    off_topic: bool = False,
) -> ScoreResult:
    """
    Combine similarity and LLM results into a final ScoreResult.

    Args:
        similarity_score: Normalized similarity score [0–10].
        raw_cosine:       Raw cosine similarity value [0–1].
        llm_result:       Dict from app.llm.evaluate_with_llm().
        question:         The original question (for Bloom's detection).
        concept_coverage: Share of model-answer concepts found in the student
                          answer (from the Concept Extraction Agent).
        manipulation_suspected: Caps confidence when the answer may have tried
                          to steer the grader.
        evidence_rate:    Share of quoted evidence verified in the answer.

    Returns:
        ScoreResult instance.
    """
    from app.calibration import apply_calibration
    from app.rubric import DEFAULT_WEIGHTS, score_breakdown

    if "score" not in llm_result:
        raise ValueError("LLM result has no score; refusing to invent one.")
    screening = screening or {}
    weights = llm_result.get("weights") or DEFAULT_WEIGHTS
    criterion_scores = {c["key"]: c["score"] for c in llm_result.get("criteria_scores", []) if c.get("key")}
    breakdown = score_breakdown(
        criterion_scores, weights, max_marks or 10.0, llm_result.get("llm_verdict"),
        invalid=bool(screening.get("invalid")), off_topic=off_topic, copied=bool(screening.get("copied")),
    )
    llm_score = breakdown["raw_total"]  # rubric total before any verdict cap
    sim_weight, llm_weight = _configured_weights()
    hybrid = compute_hybrid_score(similarity_score, llm_score, sim_weight, llm_weight)
    method = llm_result.get("method", "unknown")

    calibrated = apply_calibration(raw_cosine, llm_score, method)
    if calibrated is not None:
        final = calibrated["score"]
        calibration = {**calibrated["info"], "applied": True, "uncalibrated_score": hybrid}
    else:
        final = hybrid
        calibration = {"applied": False}
    if breakdown["cap"]["limit"] is not None and final > breakdown["cap"]["limit"]:
        final = breakdown["cap"]["limit"]
        breakdown["cap"]["applied"] = True
        breakdown["cap"]["reason"] = f"{breakdown['verdict_label']} answers are capped at {breakdown['cap']['limit']:g}/10."
    final = round(final, 2)
    if final != breakdown["total"]:
        breakdown["adjusted_by"] = "calibration" if calibration["applied"] else "similarity weight"
    breakdown["total"] = final
    breakdown["percentage"] = round(final * 10, 1)
    breakdown["marks"] = round(final / 10 * breakdown["max_marks"], 2)
    breakdown["marks_rounded"] = round(breakdown["marks"] * 2) / 2

    strengths = llm_result.get("strengths", [])
    missing = llm_result.get("missing_concepts", [])
    criteria = llm_result.get("criteria_scores", [])

    confidence, confidence_factors = estimate_confidence(
        similarity_score=similarity_score,
        llm_score=llm_score,
        evaluation_method=method,
        sample_agreement=(llm_result.get("consensus") or {}).get("agreement"),
        evidence_rate=evidence_rate,
        manipulation_suspected=manipulation_suspected,
    )

    coverage = (
        round(float(concept_coverage), 3)
        if concept_coverage is not None
        else calculate_concept_coverage(strengths, missing)
    )
    bloom_level, bloom_name = detect_bloom_level(question)

    return ScoreResult(
        similarity_score   = similarity_score,
        llm_score          = llm_score,
        final_score        = final,
        grade              = score_to_grade(final),
        missing_concepts   = missing,
        strengths          = strengths,
        criteria_scores    = criteria,
        rubric_feedback    = llm_result.get("rubric_feedback", ""),
        feedback           = llm_result.get("feedback", ""),
        evaluation_method  = method,
        raw_cosine_similarity = raw_cosine,
        confidence_score   = confidence,
        concept_coverage   = coverage,
        bloom_level        = bloom_level,
        bloom_name         = bloom_name,
        model              = llm_result.get("model"),
        weights            = {"similarity": round(sim_weight, 3), "llm": round(llm_weight, 3)},
        confidence_factors = confidence_factors,
        calibration        = calibration,
        verdict            = breakdown["verdict"],
        verdict_label      = breakdown["verdict_label"],
        verdict_reason     = llm_result.get("verdict_reason") or breakdown["verdict_reason"]
                             if breakdown["verdict"] == llm_result.get("llm_verdict") else breakdown["verdict_reason"],
        breakdown          = breakdown,
        key_points         = llm_result.get("key_points", []),
        weaknesses         = llm_result.get("weaknesses", []),
        improvements       = llm_result.get("improvements", []),
        model_answer       = llm_result.get("model_answer", ""),
        max_marks          = breakdown["max_marks"],
        marks              = breakdown["marks"],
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
        question="What is photosynthesis?",
    )
    print(result.to_dict())
