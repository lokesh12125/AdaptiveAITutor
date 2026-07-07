from app.llm_module import (
    build_evaluation_prompt,
    evaluate_with_rules,
    _validate_llm_result,
)


def test_build_evaluation_prompt_includes_rubric_and_context():
    prompt = build_evaluation_prompt(
        question="Explain photosynthesis.",
        model_answer="Plants convert light into glucose.",
        student_answer="Plants make food using light.",
        rubric="Award marks for chlorophyll, carbon dioxide, water, and glucose.",
        retrieved_context=[
            {
                "source": "teacher-notes.txt",
                "text": "Photosynthesis occurs in chloroplasts.",
            }
        ],
    )

    assert "Teacher Rubric:" in prompt
    assert "Award marks for chlorophyll" in prompt
    assert "Additional Retrieved Teacher Context:" in prompt
    assert "teacher-notes.txt" in prompt
    assert "Photosynthesis occurs in chloroplasts." in prompt


def test_validate_llm_result_preserves_criteria_scores():
    result = _validate_llm_result(
        {
            "score": 8.5,
            "criteria_scores": [
                {
                    "criterion": "Accuracy",
                    "score": 9,
                    "max_score": 10,
                    "evidence": "Correctly mentions light.",
                    "reason": "Mostly accurate.",
                }
            ],
            "missing_concepts": ["chlorophyll"],
            "strengths": ["mentions light"],
            "rubric_feedback": "Good rubric coverage.",
            "feedback": "Strong answer.",
        }
    )

    assert result["score"] == 8.5
    assert result["criteria_scores"][0]["criterion"] == "Accuracy"
    assert result["criteria_scores"][0]["score"] == 9.0
    assert result["rubric_feedback"] == "Good rubric coverage."


def test_rule_based_evaluator_returns_rubric_scores_without_api_key():
    result = evaluate_with_rules(
        question="Explain photosynthesis.",
        model_answer="Photosynthesis uses sunlight and carbon dioxide to make glucose.",
        student_answer="Plants use sunlight to make glucose.",
        rubric="- Sunlight\n- Glucose\n- Carbon dioxide",
    )

    assert result["method"] == "rule-based"
    assert result["criteria_scores"]
    assert {item["criterion"] for item in result["criteria_scores"]} == {
        "Sunlight",
        "Glucose",
        "Carbon dioxide",
    }
