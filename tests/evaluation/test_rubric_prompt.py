import json

import pytest

from app.llm import (
    EVALUATION_SYSTEM_PROMPT,
    LLMOutputError,
    build_evaluation_prompt,
    evaluate_with_rules,
    parse_evaluation,
)
from app.rubric import CRITERION_KEYS
from tests.conftest import make_llm_json


def test_prompt_carries_question_context_key_points_and_notes():
    prompt = build_evaluation_prompt(
        question="Explain photosynthesis.",
        model_answer="Plants convert light into glucose.",
        student_answer="Plants make food using light.",
        rubric="Award marks for chlorophyll.",
        retrieved_context=[{"source": "teacher-notes.txt", "text": "Photosynthesis occurs in chloroplasts."}],
        key_points=["Light energy", "Chlorophyll"],
        topic="Biology",
        difficulty="easy",
        max_marks=5,
    )
    assert "Topic: Biology\nDifficulty: easy\nMaximum marks: 5" in prompt
    assert "<key_points>\n- Light energy\n- Chlorophyll\n</key_points>" in prompt
    assert "Teacher notes: Award marks for chlorophyll." in prompt
    assert '<document index="1" source="teacher-notes.txt">' in prompt
    assert "<student_answer>\nPlants make food using light.\n</student_answer>" in prompt
    assert "far from the question" not in prompt


def test_prompt_without_reference_asks_for_a_model_answer():
    prompt = build_evaluation_prompt("What is a mutex?", None, "A lock for threads.", relevance_warning=True)
    assert "None provided. Use your own expertise" in prompt
    assert "Derive 3 to 6 key points yourself" in prompt
    assert "far from the question" in prompt


def test_system_prompt_defines_every_criterion_and_strictness():
    for key in CRITERION_KEYS:
        assert f"- {key}:" in EVALUATION_SYSTEM_PROMPT
    assert "Do not give credit for vague statements" in EVALUATION_SYSTEM_PROMPT
    assert "A long answer is not a better answer" in EVALUATION_SYSTEM_PROMPT


def test_parse_evaluation_validates_and_clamps():
    data = make_llm_json(7, correctness=14, clarity=-3, verdict="Partially Correct")
    data["key_points"] = [{"point": "x", "status": "DONE", "evidence": ""}]
    result = parse_evaluation(json.dumps(data))
    assert result.criteria.correctness.score == 10.0
    assert result.criteria.clarity.score == 0.0
    assert result.verdict == "partially_correct"
    assert result.key_points[0].status == "missing"  # unknown status → missing


def test_unknown_verdict_is_normalised():
    assert parse_evaluation(json.dumps(make_llm_json(5, verdict="excellent"))).verdict == "partially_correct"


def test_parse_evaluation_accepts_markdown_fences():
    raw = "```json\n" + json.dumps(make_llm_json(7.5)) + "\n```"
    assert parse_evaluation(raw).criteria.examples.score == 7.5


@pytest.mark.parametrize("raw", ["", "not json", "[1, 2]", '{"feedback": "missing criteria"}'])
def test_parse_evaluation_rejects_bad_output(raw):
    with pytest.raises(LLMOutputError):
        parse_evaluation(raw)


def test_rule_based_estimate_uses_the_same_seven_criteria():
    result = evaluate_with_rules(
        question="Explain photosynthesis.",
        model_answer="Photosynthesis uses sunlight and carbon dioxide to make glucose.",
        student_answer="Plants use sunlight to make glucose.",
        key_points=["Sunlight", "Carbon dioxide"],
    )
    assert result["method"] == "rule-based"
    assert [c["key"] for c in result["criteria_scores"]] == list(CRITERION_KEYS)
    assert {kp["point"]: kp["status"] for kp in result["key_points"]} == {"Sunlight": "covered",
                                                                         "Carbon dioxide": "missing"}
    assert "Offline estimate" in result["feedback"]
