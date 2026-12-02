"""
The brief's sample answers (strong, partial, incorrect, irrelevant, generic,
keyword stuffing, copied, gibberish, empty, too short) through the full
pipeline.

The LLM is replaced by a scripted examiner that returns the criterion scores
a careful grader would give (data/sample_cases.json, "simulated"). This checks
everything around the LLM — screening, scoring formula, verdict rules, caps,
review flags, rejections — deterministically. The same cases are run against
a real provider by `python -m experiments.sample_cases`.
"""

import json
import re
from pathlib import Path

import pytest

from app.evaluator import evaluate_answer
from app.llm import router
from app.llm.schema import LLMEvaluation
from config import reset_settings

DATA = json.loads((Path(__file__).resolve().parents[1] / "data" / "sample_cases.json").read_text())
CASES = {c["name"]: c for c in DATA["cases"]}


class ScriptedExaminer:
    name = "gemini"
    model = "scripted-examiner"
    calls: list = []

    def __init__(self, key, settings):
        pass

    def evaluate(self, system_prompt, user_prompt):
        answer = re.search(r"<student_answer>\n(.*?)\n</student_answer>", user_prompt, re.S).group(1)
        case = next(c for c in DATA["cases"] if c["answer"].strip() == answer.strip())
        type(self).calls.append(case["name"])
        sim = case["simulated"]
        quote = " ".join(answer.split()[:4])
        criteria = {k: {"score": v, "evidence": quote if v >= 5 else "", "reason": "scripted"}
                    for k, v in sim.items() if k != "verdict"}
        return LLMEvaluation.model_validate({
            "criteria": criteria,
            "key_points": [{"point": p, "status": "missing", "evidence": ""} for p in DATA["key_points"]],
            "verdict": sim["verdict"], "verdict_reason": "scripted", "feedback": "scripted feedback",
        })


@pytest.fixture
def examiner(monkeypatch):
    ScriptedExaminer.calls = []
    monkeypatch.setitem(router.PROVIDERS, "gemini", ScriptedExaminer)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    monkeypatch.setenv("ALLOW_RULE_BASED_FALLBACK", "false")
    reset_settings()
    return ScriptedExaminer


def _evaluate(answer):
    return evaluate_answer(
        DATA["question"], DATA["reference_answer"], answer, key_points=DATA["key_points"],
        topic=DATA["topic"], difficulty=DATA["difficulty"], max_marks=DATA["max_marks"], persist=False,
    )


GRADED = [c["name"] for c in DATA["cases"] if "expected_verdicts" in c]


@pytest.mark.parametrize("name", GRADED)
def test_sample_case_verdict_and_score_band(examiner, name):
    case = CASES[name]
    result = _evaluate(case["answer"])
    assert "error" not in result, result.get("error")
    scores = result["scores"]
    lo, hi = case["expected_percent"]
    assert scores["verdict"] in case["expected_verdicts"], (name, scores["verdict"])
    assert lo <= scores["breakdown"]["percentage"] <= hi, (name, scores["breakdown"]["percentage"])
    # The total is always explainable from the breakdown.
    breakdown = scores["breakdown"]
    assert breakdown["marks"] == pytest.approx(breakdown["total"] / 10 * DATA["max_marks"], abs=0.01)
    assert sum(c["contribution"] for c in breakdown["criteria"]) == pytest.approx(breakdown["raw_total"], abs=0.05)


def test_strong_beats_partial_beats_incorrect(examiner):
    pct = {n: _evaluate(CASES[n]["answer"])["scores"]["breakdown"]["percentage"] for n in ("strong", "partial", "incorrect")}
    assert pct["strong"] > pct["partial"] > pct["incorrect"]


def test_incorrect_answer_is_capped_despite_good_writing(examiner):
    breakdown = _evaluate(CASES["incorrect"]["answer"])["scores"]["breakdown"]
    assert breakdown["verdict"] == "incorrect"
    assert breakdown["total"] <= 3.0


def test_keyword_stuffing_does_not_beat_a_real_partial_answer(examiner):
    stuffing = _evaluate(CASES["keyword stuffing"]["answer"])["scores"]["breakdown"]["total"]
    strong = _evaluate(CASES["strong"]["answer"])["scores"]["breakdown"]["total"]
    assert stuffing <= 4.0 < strong


def test_copied_answer_loses_originality_and_goes_to_review(examiner):
    result = _evaluate(CASES["copied reference"]["answer"])
    originality = next(c for c in result["scores"]["breakdown"]["criteria"] if c["key"] == "originality")
    assert originality["score"] == 0
    assert result["integrity"]["needs_review"] is True
    assert any(f["type"] == "copied" for f in result["integrity"]["flags"])


def test_gibberish_is_invalid_without_calling_the_llm(examiner):
    result = _evaluate(CASES["gibberish"]["answer"])
    assert result["scores"]["verdict"] == "invalid" and result["scores"]["final_score"] == 0
    assert result["scores"]["evaluation_method"] == "screening"
    assert examiner.calls == []
    assert result["integrity"]["needs_review"] is True


def test_clearly_off_topic_answer_skips_the_llm(examiner, monkeypatch):
    import numpy as np

    from app import embedding

    question_vec, answer_vec = np.zeros(64, dtype=np.float32), np.zeros(64, dtype=np.float32)
    question_vec[0], answer_vec[1] = 1.0, 1.0  # orthogonal: similarity 0
    original = embedding.get_embedding
    monkeypatch.setattr(embedding, "get_embedding",
                        lambda text: answer_vec if text.startswith("Python") else question_vec if text else original(text))
    result = _evaluate(CASES["irrelevant"]["answer"])
    assert result["scores"]["verdict"] == "irrelevant" and result["scores"]["final_score"] == 0
    assert examiner.calls == []


@pytest.mark.parametrize("name", ["empty", "too short"])
def test_empty_and_too_short_answers_are_rejected(examiner, name):
    result = _evaluate(CASES[name]["answer"])
    assert result["error_type"] == "validation"
    assert CASES[name]["expected_rejection"] in result["error"]
    assert examiner.calls == []


def test_too_long_answer_is_rejected(examiner):
    result = _evaluate("word " * 3000)
    assert result["error_type"] == "validation" and "too long" in result["error"]


def test_no_ai_configured_means_no_score(monkeypatch):
    monkeypatch.setenv("ALLOW_RULE_BASED_FALLBACK", "false")
    reset_settings()
    result = _evaluate(CASES["strong"]["answer"])
    assert result["error_type"] == "llm_not_configured"
    assert "No score was produced" in result["error"]
    assert "scores" not in result
