"""The learner skill model (sk-1.0): pure behaviour, and the skill map it reads. No database needed."""
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from app.tutoring import skills as model

CONTENT = Path(__file__).resolve().parents[2] / "content"
LOOP = [{"skill": "tech.loops.running-totals", "weight": 0.5}, {"skill": "core.loop-boundaries", "weight": 0.25}, {"skill": "core.accumulators", "weight": 0.25}]
NOW = datetime(2026, 11, 1, tzinfo=UTC)


def facts(category="wrong_answer", issue="logic:general", ratio=0.0, **extra):
    return model.AttemptFacts(category=category, issue_key=issue, ratio=ratio, graded=True, same_code_as_previous=False, **extra)


def run(attempt, beliefs=None, difficulty=0.0, experience="some", weights=LOOP):
    return model.assess(attempt, weights, beliefs or {}, difficulty, experience, now=NOW)


def means(assessment):
    return {skill: belief.mean for skill, belief in assessment.beliefs.items()}


def test_starting_point_follows_the_onboarding_answer():
    assert model.prior_belief("x", "new").mean < model.prior_belief("x", "some").mean < model.prior_belief("x", "intermediate").mean < model.prior_belief("x", "advanced").mean
    assert model.prior_belief("x", None).mean == model.prior_belief("x", "some").mean


def test_a_solve_raises_every_skill_the_problem_uses_and_a_failure_lowers_them():
    solved = run(facts("accepted", "accepted", 1.0))
    failed = run(facts("wrong_answer", "logic:general", 0.0))
    for row in LOOP:
        assert means(solved)[row["skill"]] > model.prior_belief(row["skill"], "some").mean > means(failed)[row["skill"]]
    assert solved.predicted > solved.predicted_before and failed.predicted < failed.predicted_before


def test_off_by_one_blames_loop_boundaries_not_the_technique():
    result = run(facts("wrong_answer", "logic:off_by_one", 1 / 12))
    start = model.prior_belief("x", "some").mean
    assert result.blamed == ["core.loop-boundaries"]
    assert means(result)["core.loop-boundaries"] < start
    assert means(result)["tech.loops.running-totals"] >= start, "the approach was right, so the technique is not marked down"


def test_a_syntax_error_is_evidence_only_about_writing_valid_python():
    result = run(facts("syntax", "syntax:missing_colon"))
    assert [o.skill for o in result.observations] == ["habit.syntax"]
    assert means(result)["habit.syntax"] < model.prior_belief("x", "some").mean


def test_failing_only_large_inputs_blames_efficiency():
    results = [("typical", True), ("empty input", True), ("efficiency check", False)]
    result = run(facts("timeout", "timeout:general", 2 / 3, test_results=results))
    assert result.blamed == ["habit.efficiency"]
    assert means(result)["tech.loops.running-totals"] >= model.prior_belief("x", "some").mean


def test_failing_unusual_inputs_blames_that_habit():
    result = run(facts("partial", "logic:edge_case", 0.9, test_results=[("typical", True), ("empty input", False)]))
    assert result.blamed == ["habit.edge-cases"]


def test_unusual_and_large_input_tests_feed_the_habits_when_nothing_else_does():
    result = run(facts("accepted", "accepted", 1.0, test_results=[("empty input", True), ("large input", True)]))
    reasons = {o.skill: o.reason for o in result.observations}
    assert reasons["habit.edge-cases"] == reasons["habit.efficiency"] == "test_categories"


@pytest.mark.parametrize("change", [{"graded": False}, {"same_code_as_previous": True}])
def test_runs_hints_and_unchanged_code_change_nothing(change):
    attempt = facts("wrong_answer", "logic:general")
    for key, value in change.items():
        setattr(attempt, key, value)
    result = run(attempt)
    assert not result.updated and result.observations == [] and result.predicted == result.predicted_before


def test_help_makes_a_solve_count_for_less():
    alone = run(facts("accepted", "accepted", 1.0))
    helped = run(facts("accepted", "accepted", 1.0, max_hint_level=3))
    assert alone.predicted > helped.predicted > helped.predicted_before


def test_repeated_failures_on_one_problem_count_for_less_each_time():
    first = run(facts("wrong_answer", "logic:general"))
    fifth = run(facts("wrong_answer", "logic:general", earlier_failures=4))
    assert first.predicted < fifth.predicted < first.predicted_before


def test_learner_added_problems_count_half():
    curriculum = run(facts("accepted", "accepted", 1.0))
    imported = run(facts("accepted", "accepted", 1.0, source_type="imported"))
    assert curriculum.predicted > imported.predicted > imported.predicted_before


def test_uncertainty_narrows_with_evidence_and_widens_with_time_away():
    beliefs = {}
    widths = []
    for _ in range(6):
        result = run(facts("accepted", "accepted", 1.0), beliefs)
        beliefs = result.beliefs
        widths.append(result.interval[1] - result.interval[0])
    assert widths == sorted(widths, reverse=True)
    belief = beliefs["tech.loops.running-totals"]
    assert belief.effective_sd(NOW + timedelta(days=90)) > belief.effective_sd(NOW) == pytest.approx(belief.sd)
    assert belief.effective_sd(NOW + timedelta(days=10000)) == model.POLICY["prior_sd"]


def test_bands_need_evidence():
    belief = model.Belief(skill="x", mean=3.0, sd=0.3, evidence=1.0)
    assert model.band(belief) == "not_enough_evidence"
    belief.evidence = 3.0
    assert model.band(belief) == "strong"


def test_a_harder_problem_is_predicted_lower():
    beliefs = run(facts("accepted", "accepted", 1.0)).beliefs
    easy, _ = model.predict(LOOP, beliefs, model.item_prior("easy"))
    hard, _ = model.predict(LOOP, beliefs, model.item_prior("hard"))
    assert easy > hard


def test_difficulty_calibration_moves_toward_what_learners_do_and_settles():
    assert model.calibrated_difficulty(0.0, 0, predicted=0.4, outcome=1.0) < 0.0, "solved more often than predicted: easier"
    assert model.calibrated_difficulty(0.0, 0, predicted=0.6, outcome=0.0) > 0.0
    early = abs(model.calibrated_difficulty(0.0, 0, 0.5, 1.0))
    later = abs(model.calibrated_difficulty(0.0, 200, 0.5, 1.0))
    assert later < early
    assert model.first_attempt_outcome("accepted") == 1.0 and model.first_attempt_outcome("partial") == 0.0, "difficulty is about solving"


def test_placement_counts_a_right_answer_less_than_a_wrong_one():
    start = model.prior_belief("core.for-loops", "some").mean
    right = model.placement({}, [(["core.for-loops"], True)], "some", now=NOW)["core.for-loops"].mean - start
    wrong = start - model.placement({}, [(["core.for-loops"], False)], "some", now=NOW)["core.for-loops"].mean
    assert 0 < right < wrong


# ---- the skill map the model reads

def test_every_problem_maps_to_known_skills_with_weights_adding_to_one():
    catalogue = {s["id"]: s for s in yaml.safe_load((CONTENT / "skills.yaml").read_text())}
    mapping = yaml.safe_load((CONTENT / "problem_skills.yaml").read_text())
    assert len(mapping) >= 450
    for problem, rows in mapping.items():
        assert rows, problem
        assert all(row["skill"] in catalogue for row in rows), problem
        assert abs(sum(row["weight"] for row in rows) - 1.0) < 1e-6, problem
        assert all(catalogue[row["skill"]]["kind"] in ("technique", "construct", "topic") for row in rows), "habits are evidenced, not tagged"


def test_skill_prerequisites_exist_and_form_no_cycle():
    catalogue = {s["id"]: s for s in yaml.safe_load((CONTENT / "skills.yaml").read_text())}
    for skill in catalogue.values():
        assert all(p in catalogue for p in skill["prerequisites"]), skill["id"]
    state: dict[str, int] = {}

    def visit(node: str) -> None:
        state[node] = 1
        for nxt in catalogue[node]["prerequisites"]:
            assert state.get(nxt) != 1, f"cycle through {node} and {nxt}"
            if nxt not in state:
                visit(nxt)
        state[node] = 2

    for skill_id in catalogue:
        if skill_id not in state:
            visit(skill_id)


def test_every_diagnosis_rule_names_a_skill_in_the_map():
    catalogue = {s["id"] for s in yaml.safe_load((CONTENT / "skills.yaml").read_text())}
    for _, skills, _ in model.BLAME:
        assert set(skills) <= catalogue
