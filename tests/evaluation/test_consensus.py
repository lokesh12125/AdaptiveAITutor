import threading

import pytest

from app.llm import evaluate_with_llm, router
from app.llm.consensus import aggregate_evaluations, agreement_from_spread
from app.llm.providers import ProviderError
from app.llm.schema import LLMEvaluation
from app.rubric import DEFAULT_WEIGHTS
from app.scoring import estimate_confidence
from config import reset_settings
from tests.conftest import make_llm_json

ARGS = dict(
    question="What is photosynthesis?",
    model_answer="Plants convert light, water and CO2 into glucose and oxygen.",
    student_answer="Plants use sunlight to make glucose.",
)


def _ev(score, **extra):
    return LLMEvaluation.model_validate(make_llm_json(score, **extra))


def test_median_per_criterion_and_representative_feedback():
    samples = [
        ("gemini", "m", _ev(6.0, feedback="six")),
        ("gemini", "m", _ev(8.0, feedback="eight")),
        ("gemini", "m", _ev(7.0, feedback="seven")),
    ]
    result = aggregate_evaluations(samples, DEFAULT_WEIGHTS)
    assert result["score"] == 7.0
    assert result["feedback"] == "seven"
    assert result["consensus"]["spread"] == 2.0
    assert result["consensus"]["agreement"] == 0.5
    assert all(c["score"] == 7.0 for c in result["criteria_scores"])
    assert len(result["criteria_scores"]) == 7


def test_each_criterion_takes_its_own_median():
    samples = [
        ("gemini", "m", _ev(6, correctness=5, clarity=9)),
        ("gemini", "m", _ev(6, correctness=7, clarity=6)),
        ("gemini", "m", _ev(6, correctness=9, clarity=7)),
    ]
    criteria = {c["key"]: c for c in aggregate_evaluations(samples, DEFAULT_WEIGHTS)["criteria_scores"]}
    assert criteria["correctness"]["score"] == 7.0
    assert criteria["clarity"]["score"] == 7.0
    assert criteria["clarity"]["sample_scores"] == [9.0, 6.0, 7.0]
    assert criteria["correctness"]["weight"] == 30


def test_key_point_status_is_a_majority_vote():
    def points(status):
        return [{"point": "Circular wait", "status": status, "evidence": ""}]

    samples = [("gemini", "m", _ev(6, key_points=points(s))) for s in ("covered", "missing", "covered")]
    merged = aggregate_evaluations(samples, DEFAULT_WEIGHTS)["key_points"]
    assert merged == [{"point": "Circular wait", "status": "covered", "evidence": ""}]


def test_different_key_points_fall_back_to_representative():
    samples = [
        ("gemini", "m", _ev(5, key_points=[{"point": "A", "status": "covered", "evidence": ""}])),
        ("gemini", "m", _ev(6, key_points=[{"point": "B", "status": "missing", "evidence": ""}])),
        ("gemini", "m", _ev(9, key_points=[{"point": "C", "status": "covered", "evidence": ""}])),
    ]
    assert [kp["point"] for kp in aggregate_evaluations(samples, DEFAULT_WEIGHTS)["key_points"]] == ["B"]


def test_verdict_is_a_majority_vote():
    samples = [("gemini", "m", _ev(4, verdict=v)) for v in ("incomplete", "incomplete", "partially_correct")]
    assert aggregate_evaluations(samples, DEFAULT_WEIGHTS)["llm_verdict"] == "incomplete"


def test_any_manipulation_flag_wins():
    samples = [("gemini", "m", _ev(7)),
               ("gemini", "m", _ev(7, manipulation_detected=True, manipulation_note="asked for 10"))]
    result = aggregate_evaluations(samples, DEFAULT_WEIGHTS)
    assert result["manipulation_detected"] is True and result["manipulation_note"] == "asked for 10"


@pytest.mark.parametrize("spread, expected", [(0, 1.0), (1, 0.75), (2, 0.5), (4, 0.0), (6, 0.0)])
def test_agreement_from_spread(spread, expected):
    assert agreement_from_spread(spread) == expected


def _scripted_provider(name, scores, fail_first=0):
    """Provider returning uniform criterion scores in order; the first `fail_first` calls fail."""
    state = {"calls": 0}
    lock = threading.Lock()

    class Scripted:
        def __init__(self, api_key, settings):
            pass

        def evaluate(self, system_prompt, user_prompt):
            with lock:
                state["calls"] += 1
                n = state["calls"]
            if n <= fail_first:
                raise ProviderError(name, "temporary failure")
            return _ev(scores[(n - fail_first - 1) % len(scores)])

    Scripted.name = name
    Scripted.model = f"{name}-model"
    return Scripted, state


def test_router_grades_several_times_in_parallel(monkeypatch):
    provider, state = _scripted_provider("gemini", [6.0, 7.0, 8.0])
    monkeypatch.setitem(router.PROVIDERS, "gemini", provider)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    monkeypatch.setenv("GRADING_SAMPLES", "3")
    reset_settings()

    result = evaluate_with_llm(**ARGS)

    assert state["calls"] == 3
    assert result["score"] == 7.0
    assert sorted(result["consensus"]["scores"]) == [6.0, 7.0, 8.0]


def test_partial_sample_failure_still_grades(monkeypatch):
    provider, _ = _scripted_provider("gemini", [7.0], fail_first=1)
    monkeypatch.setitem(router.PROVIDERS, "gemini", provider)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    reset_settings()

    result = evaluate_with_llm(**ARGS, samples=3)

    assert result["consensus"]["samples"] == 2
    assert [a["status"] for a in result["provider_attempts"]].count("failed") == 1


def test_second_opinion_provider_adds_an_independent_grading(monkeypatch):
    gemini, _ = _scripted_provider("gemini", [6.0])
    openai_, openai_state = _scripted_provider("openai", [9.0])
    monkeypatch.setitem(router.PROVIDERS, "gemini", gemini)
    monkeypatch.setitem(router.PROVIDERS, "openai", openai_)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    monkeypatch.setenv("SECOND_OPINION_PROVIDER", "openai")
    reset_settings()

    result = evaluate_with_llm(**ARGS, samples=2)

    assert openai_state["calls"] == 1
    assert result["method"] == "gemini"
    assert {g["provider"] for g in result["consensus"]["graders"]} == {"gemini", "openai"}
    assert result["consensus"]["spread"] == 3.0


def test_confidence_uses_agreement_and_evidence():
    high, factors = estimate_confidence(7, 7, "gemini", sample_agreement=1.0, evidence_rate=1.0)
    low, _ = estimate_confidence(7, 7, "gemini", sample_agreement=0.0, evidence_rate=0.0)
    single, single_factors = estimate_confidence(7, 7, "gemini")
    capped, _ = estimate_confidence(7, 7, "gemini", sample_agreement=1.0, evidence_rate=1.0, manipulation_suspected=True)

    assert high > single > low
    assert single == 0.75  # one grading cannot claim more
    assert factors["sample_agreement"] == 1.0
    assert single_factors["sample_agreement"] is None
    assert capped == 0.5
