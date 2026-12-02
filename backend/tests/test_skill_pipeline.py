"""The learner skill model through the real pipeline: what is stored, what the agents use, and who calibrates problems."""
import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope
from app.models import LearnerMisconception, LearnerSkillState, Problem, SkillObservation
from app.tutoring import planner as planner_agent
from app.tutoring import skills as model

OFF_BY_ONE = "def sum_to_n(n):\n    total = 0\n    for i in range(1, n):\n        total += i\n    return total\n"
RIGHT = "def sum_to_n(n):\n    return n * (n + 1) // 2\n"
MISSING_COLON = "def sum_to_n(n)\n    return n\n"


def trace_output(learner, run, stage):
    trace = learner.client.get(f"/api/runs/{run['id']}/trace").json()
    return next(step for step in trace["steps"] if step["stage"] == stage)["output"]


def states(user_id):
    with session_scope() as db:
        return {row.skill_id: (row.mean, row.sd, row.evidence) for row in db.scalars(select(LearnerSkillState).where(LearnerSkillState.user_id == user_id)).all()}


def rating(problem_id):
    with session_scope() as db:
        row = db.get(Problem, problem_id)
        return row.rating, row.rating_count


def test_every_curriculum_problem_has_skills_and_a_difficulty(app_ready):
    with session_scope() as db:
        rows = db.scalars(select(Problem).where(Problem.owner_id.is_(None), Problem.archived.is_(False))).all()
        assert rows and all(row.skills for row in rows) and all(row.rating is not None for row in rows)
        assert abs(sum(r["weight"] for r in db.get(Problem, "sum-to-n").skills) - 1) < 1e-6


def test_off_by_one_is_stored_against_loop_boundaries(learner):
    run = learner.submit("sum-to-n", OFF_BY_ONE)
    cognitive = trace_output(learner, run, "cognitive_state")
    assert cognitive["skills_blamed"] == ["core.loop-boundaries"]
    stored = states(learner.id)
    start = model.prior_belief("x", None).mean
    assert stored["core.loop-boundaries"][0] < start
    assert stored["tech.loops.running-totals"][0] >= start, "the approach was right"
    with session_scope() as db:
        reasons = {o.skill_id: o.reason for o in db.scalars(select(SkillObservation).where(SkillObservation.user_id == learner.id)).all()}
    assert reasons["core.loop-boundaries"] == "blamed:logic:off_by_one"
    assert run["response"]["estimates"]["problem_chance"] is not None


def test_a_solve_raises_the_chance_and_a_syntax_error_touches_only_valid_python(learner):
    syntax = learner.submit("sum-to-n", MISSING_COLON)
    assert set(states(learner.id)) == {"habit.syntax"}
    assert trace_output(learner, syntax, "cognitive_state")["skills_blamed"] == []
    solved = learner.submit("sum-to-n", RIGHT)
    cognitive = trace_output(learner, solved, "cognitive_state")
    assert cognitive["skill_chance"] > cognitive["skill_chance_before"]
    assert solved["response"]["plan"]["predicted_success"] is not None


def test_hint_requests_and_unchanged_code_add_no_skill_evidence(learner):
    learner.submit("sum-to-n", OFF_BY_ONE)
    before = states(learner.id)
    learner.hint("sum-to-n", OFF_BY_ONE)
    learner.submit("sum-to-n", OFF_BY_ONE)
    assert states(learner.id) == before


def test_a_real_first_attempt_calibrates_difficulty_once(learner):
    start = rating("count-multiples")
    learner.submit("count-multiples", "def count_multiples(n, k):\n    return 0\n")
    after_first = rating("count-multiples")
    assert after_first[1] == start[1] + 1 and after_first[0] != start[0]
    learner.submit("count-multiples", "def count_multiples(n, k):\n    return 1\n")
    assert rating("count-multiples") == after_first, "only a learner's first real attempt calibrates a problem"


def test_help_before_the_first_attempt_means_it_does_not_calibrate(learner):
    start = rating("count-multiples")
    learner.hint("count-multiples", "def count_multiples(n, k):\n    return 0\n")
    learner.submit("count-multiples", "def count_multiples(n, k):\n    return 0\n")
    assert rating("count-multiples") == start, "an assisted attempt says nothing about solving alone"


def test_a_syntax_slip_first_leaves_the_next_attempt_to_calibrate(make_learner):
    learner = make_learner()
    start = rating("count-multiples")
    learner.submit("count-multiples", "def count_multiples(n, k)\n    return 0\n")
    assert rating("count-multiples") == start
    learner.submit("count-multiples", "def count_multiples(n, k):\n    return 0\n")
    assert rating("count-multiples")[1] == start[1] + 1


def test_demo_and_opted_out_accounts_never_calibrate(app_ready, make_learner):
    start = rating("sum-odds-only")
    client = TestClient(app_ready)
    client.post("/api/auth/demo", json={"role": "student"})
    run = client.post("/api/problems/sum-odds-only/submit", json={"code": "def sum_odds(n):\n    return 0\n", "idempotency_key": uuid.uuid4().hex}).json()
    for _ in range(300):
        if client.get(f"/api/runs/{run['id']}").json()["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    private = make_learner()
    private.client.put("/api/me/preferences", json={"preferences": {"share_anonymous_outcomes": False}})
    private.submit("sum-odds-only", "def sum_odds(n):\n    return 0\n")
    assert rating("sum-odds-only") == start


def test_a_mistake_seen_on_another_problem_starts_at_a_targeted_hint(learner):
    learner.submit("sum-to-n", OFF_BY_ONE)
    second = learner.submit("sum-of-evens-to-n", "def sum_evens(n):\n    total = 0\n    for i in range(2, n, 2):\n        total += i\n    return total\n")
    decision = trace_output(learner, second, "dsda")
    assert "RECURRING_MISTAKE" in decision["reason_codes"] and decision["selected_level"] >= 2
    with session_scope() as db:
        row = db.get(LearnerMisconception, (learner.id, "logic:off_by_one"))
        assert set(row.problem_ids) == {"sum-to-n", "sum-of-evens-to-n"}
    mistakes = learner.client.get("/api/me/profile").json()["skills"]["mistakes"]
    assert mistakes[0]["family"] == "logic:off_by_one" and mistakes[0]["recurring"] is True


def test_dsda_uses_the_chance_on_this_problem_once_the_skills_have_evidence(learner):
    with session_scope() as db:
        for row in db.get(Problem, "sum-to-n").skills:
            db.add(LearnerSkillState(user_id=learner.id, skill_id=row["skill"], mean=2.0, sd=0.3, evidence=6.0, observations=8))
    run = learner.submit("sum-to-n", OFF_BY_ONE)
    decision = learner.client.get(f"/api/runs/{run['id']}").json()
    with session_scope() as db:
        from app.models import InteractionRecord
        record = db.scalars(select(InteractionRecord).where(InteractionRecord.run_id == run["id"])).first()
        evidence = record.decision["evidence"]
    assert evidence["mastery_source"] == "skills" and evidence["mastery"] == record.cognitive["skills"]["predicted"] > 0.5
    assert decision["response"]["tutor"] is None or "OFFER_INDEPENDENT" in record.decision["reason_codes"] or record.decision["timing"] in ("offer", "show_now")


def test_placement_check_gives_starting_skill_estimates(learner):
    form = learner.client.get("/api/assessments/pre").json()
    answers = {q["id"]: q["options"][0] for q in form["questions"]}
    assert learner.client.post("/api/assessments/pre", json={"answers": answers}).status_code == 200
    stored = states(learner.id)
    assert {"core.for-loops", "core.recursion", "core.sets"} <= set(stored)
    with session_scope() as db:
        assert db.scalars(select(SkillObservation).where(SkillObservation.user_id == learner.id, SkillObservation.reason == "placement_check")).first()


def test_profile_and_export_show_the_skill_estimates(learner):
    learner.submit("sum-to-n", OFF_BY_ONE)
    learner.submit("sum-to-n", RIGHT)
    report = learner.client.get("/api/me/profile").json()["skills"]
    names = {s["name"] for s in report["skills"]}
    assert {"Running totals", "Loop boundaries"} <= names
    row = next(s for s in report["skills"] if s["name"] == "Running totals")
    assert 0 <= row["low"] <= row["chance"] <= row["high"] <= 1 and row["independent_solves"] == 0 and row["assisted_solves"] in (0, 1)
    export = learner.client.get("/api/me/export").json()
    assert export["skill_estimates"] and export["skill_evidence"] and export["recurring_mistakes"]


def test_account_deletion_removes_skill_records(make_learner):
    learner = make_learner()
    learner.submit("sum-to-n", OFF_BY_ONE)
    assert learner.client.post("/api/me/delete", json={"password": learner.password}).status_code == 204
    with session_scope() as db:
        assert not db.scalars(select(LearnerSkillState).where(LearnerSkillState.user_id == learner.id)).first()
        assert not db.scalars(select(SkillObservation).where(SkillObservation.user_id == learner.id)).first()


# ---- the planner's use of predictions (pure)

def unit(**extra):
    return planner_agent.UnitView(id="loops", title="Loops", order=4, track="foundations", optional=False, prerequisites=[], patterns=["Running totals", "Digit loops"], **extra)


def test_within_a_technique_the_planner_picks_the_problem_nearest_the_target_chance():
    problems = [
        planner_agent.ProblemView(id="too-easy", title="A", unit_id="loops", difficulty="easy", pattern="Running totals", predicted=0.97),
        planner_agent.ProblemView(id="just-right", title="B", unit_id="loops", difficulty="easy", pattern="Running totals", predicted=0.72),
        planner_agent.ProblemView(id="too-hard", title="C", unit_id="loops", difficulty="easy", pattern="Running totals", predicted=0.30),
    ]
    data = planner_agent.PlannerInput(units=[unit()], problems=problems)
    assert planner_agent._pick(data, "loops", None, target_difficulty=0, pattern="Running totals").id == "just-right"


def test_with_no_predictions_the_planner_keeps_its_teaching_order():
    problems = [planner_agent.ProblemView(id=f"p{i}", title=str(i), unit_id="loops", difficulty="easy", pattern="Running totals") for i in range(3)]
    data = planner_agent.PlannerInput(units=[unit()], problems=problems)
    assert planner_agent._pick(data, "loops", None, target_difficulty=0, pattern="Running totals").id == "p0"


def test_practice_the_learner_can_already_do_is_skipped():
    able = [planner_agent.ProblemView(id=f"easy-{i}", title=str(i), unit_id="loops", difficulty="easy", pattern="Running totals", predicted=0.93, technique_evidence=3.0) for i in range(3)]
    new = [planner_agent.ProblemView(id="digits", title="D", unit_id="loops", difficulty="easy", pattern="Digit loops", predicted=0.6)]
    data = planner_agent.PlannerInput(units=[unit()], problems=able + new)
    problem, kind, pattern = planner_agent._sequence_next(data, unit(), None)
    assert pattern == "Digit loops" and problem.id == "digits"
    thin = [planner_agent.ProblemView(id=f"easy-{i}", title=str(i), unit_id="loops", difficulty="easy", pattern="Running totals", predicted=0.93, technique_evidence=0.5) for i in range(3)]
    data = planner_agent.PlannerInput(units=[unit()], problems=thin + new)
    assert planner_agent._sequence_next(data, unit(), None)[2] == "Running totals", "without enough evidence nothing is skipped"
