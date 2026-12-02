"""
app/llm/consensus.py
--------------------
Combines several independent gradings of the same answer into one result.

Every grading scores the same seven rubric criteria, so each criterion's
final score is the median across gradings, and the total is recomputed from
those medians. The written feedback comes from the grading whose total is
closest to the median, the verdict is a majority vote, and the spread of
the gradings' totals is a measured agreement signal for the confidence score.
"""

from __future__ import annotations

import statistics
from collections import Counter
from typing import List, Tuple

from app.llm.schema import LLMEvaluation

# Spread (max - min, on the 0-10 scale) at which agreement reaches zero.
_ZERO_AGREEMENT_SPREAD = 4.0


def agreement_from_spread(spread: float) -> float:
    """1.0 when all gradings match; falls linearly to 0 at a 4-point spread."""
    return round(max(0.0, 1.0 - spread / _ZERO_AGREEMENT_SPREAD), 3)


def aggregate_evaluations(samples: List[Tuple[str, str, LLMEvaluation]], weights: dict) -> dict:
    """
    Merge gradings into one result dict.

    Args:
        samples: (provider_name, model, evaluation) for each successful grading.
        weights: rubric weights (criterion key -> weight).
    """
    from app.rubric import weighted_total

    if not samples:
        raise ValueError("No gradings to aggregate.")

    evaluations = [s[2] for s in samples]
    totals = [weighted_total(e.criterion_scores(), weights) for e in evaluations]
    median_total = float(statistics.median(totals))
    rep_index = min(range(len(totals)), key=lambda i: abs(totals[i] - median_total))
    representative = evaluations[rep_index]
    result = representative.to_result_dict(weights)

    medians = {}
    merged = []
    for row in result["criteria_scores"]:
        versions = [getattr(e.criteria, row["key"]) for e in evaluations]
        median = float(statistics.median(v.score for v in versions))
        closest = min(versions, key=lambda v: abs(v.score - median))
        medians[row["key"]] = median
        merged_row = {**row, "score": round(median, 2), "evidence": closest.evidence, "reason": closest.reason}
        if len(versions) > 1:
            merged_row["sample_scores"] = [round(v.score, 2) for v in versions]
        merged.append(merged_row)
    result["criteria_scores"] = merged
    result["score"] = weighted_total(medians, weights)

    votes = Counter(e.verdict for e in evaluations).most_common()
    if len(votes) == 1 or votes[0][1] > votes[1][1]:
        result["llm_verdict"] = votes[0][0]

    result["key_points"] = _merge_key_points(evaluations, representative)
    result["missing_concepts"] = [kp["point"] for kp in result["key_points"] if kp["status"] != "covered"]

    flagged = [e for e in evaluations if e.manipulation_detected]
    result["manipulation_detected"] = bool(flagged)
    result["manipulation_note"] = next((e.manipulation_note for e in flagged if e.manipulation_note), "")

    spread = max(totals) - min(totals)
    result["consensus"] = {
        "samples": len(samples),
        "scores": [round(t, 2) for t in totals],
        "graders": [{"provider": p, "model": m, "score": round(t, 2)}
                    for (p, m, _), t in zip(samples, totals)],
        "median": round(median_total, 2),
        "spread": round(spread, 2),
        "stdev": round(statistics.pstdev(totals), 3),
        "agreement": agreement_from_spread(spread) if len(samples) > 1 else None,
    }
    return result


def single_sample_consensus(score: float) -> dict:
    return {
        "samples": 1,
        "scores": [round(score, 2)],
        "graders": [],
        "median": round(score, 2),
        "spread": 0.0,
        "stdev": 0.0,
        "agreement": None,
    }


def _merge_key_points(evaluations: List[LLMEvaluation], representative: LLMEvaluation) -> list:
    """Majority status per key point when every grading assessed the same points."""
    def norm(text: str) -> str:
        return " ".join(text.lower().split())

    lists = [[kp for kp in e.key_points if kp.point.strip()] for e in evaluations]
    base = [kp.model_dump() for kp in representative.key_points if kp.point.strip()]
    point_sets = [sorted(norm(kp.point) for kp in lst) for lst in lists]
    if not base or any(ps != point_sets[0] for ps in point_sets):
        return base

    merged = []
    for kp in base:
        versions = [next(x for x in lst if norm(x.point) == norm(kp["point"])) for lst in lists]
        votes = Counter(v.status for v in versions).most_common()
        status = votes[0][0] if (len(votes) == 1 or votes[0][1] > votes[1][1]) else kp["status"]
        evidence = next((v.evidence for v in versions if v.status == status and v.evidence), "")
        merged.append({"point": kp["point"], "status": status, "evidence": evidence})
    return merged
