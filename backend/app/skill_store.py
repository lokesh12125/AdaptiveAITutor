"""Loading and storing the learner skill model (app/tutoring/skills.py), and reporting it.

The model itself is pure. This module reads beliefs, problem skills and difficulties from the database, writes them
back, keeps the record of recurring mistakes, and builds the skills section of the profile.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select

from .models import (
    Evaluation,
    Hint,
    LearnerMisconception,
    LearnerSkillState,
    Problem,
    Skill,
    SkillObservation,
    User,
)
from .tutoring import skills as model

PLACEMENT_SKILLS_BY_UNIT = {
    "python-basics": ["core.variables"], "variables-io": ["core.variables"], "conditionals": ["core.conditionals"], "loops": ["core.for-loops", "core.loop-boundaries"],
    "functions": ["core.functions-return"], "lists-dicts": ["core.dictionaries"], "strings": ["core.indexing-slicing"], "recursion": ["core.recursion"], "hashing": ["core.sets"],
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def catalogue(db) -> dict[str, Skill]:
    return {s.id: s for s in db.scalars(select(Skill)).all()}


def weights_for(problem: Problem | dict[str, Any], known: set[str]) -> list[dict[str, Any]]:
    """A problem's skills. A learner's own question has none stored, so it uses its technique, or else its topic."""
    get = problem.get if isinstance(problem, dict) else lambda key, default=None: getattr(problem, key, default)
    stored = [row for row in (get("skills") or []) if row.get("skill") in known]
    if stored:
        return stored
    unit, pattern = get("unit_id"), get("pattern")
    technique = f"tech.{unit}.{slug(pattern)}" if pattern else None
    if technique and technique in known:
        return [{"skill": technique, "weight": 1.0}]
    return [{"skill": f"topic.{unit}", "weight": 1.0}] if f"topic.{unit}" in known else []


def difficulty_of(problem: Problem | dict[str, Any]) -> float:
    get = problem.get if isinstance(problem, dict) else lambda key, default=None: getattr(problem, key, default)
    rating = get("rating")
    return float(rating) if rating is not None else model.item_prior(get("difficulty"))


def load_beliefs(db, user_id: str) -> dict[str, model.Belief]:
    return {
        row.skill_id: model.Belief(skill=row.skill_id, mean=row.mean, sd=row.sd, evidence=row.evidence, observations=row.observations,
                                   independent_solves=row.independent_solves, assisted_solves=row.assisted_solves, last_practiced=row.last_practiced_at)
        for row in db.scalars(select(LearnerSkillState).where(LearnerSkillState.user_id == user_id)).all()
    }


def belief_to_dict(belief: model.Belief) -> dict[str, Any]:
    return {"skill": belief.skill, "mean": round(belief.mean, 4), "sd": round(belief.sd, 4), "evidence": round(belief.evidence, 3), "observations": belief.observations,
            "independent_solves": belief.independent_solves, "assisted_solves": belief.assisted_solves,
            "last_practiced": belief.last_practiced.isoformat() if belief.last_practiced else None}


def belief_from_dict(row: dict[str, Any]) -> model.Belief:
    practiced = row.get("last_practiced")
    return model.Belief(skill=row["skill"], mean=row["mean"], sd=row["sd"], evidence=row.get("evidence", 0.0), observations=row.get("observations", 0),
                        independent_solves=row.get("independent_solves", 0), assisted_solves=row.get("assisted_solves", 0),
                        last_practiced=datetime.fromisoformat(practiced) if practiced else None)


def save_beliefs(db, user_id: str, beliefs: list[model.Belief]) -> None:
    now = datetime.now(UTC)
    for belief in beliefs:
        row = db.get(LearnerSkillState, (user_id, belief.skill), with_for_update=True) or LearnerSkillState(user_id=user_id, skill_id=belief.skill)
        row.mean, row.sd, row.evidence, row.observations = belief.mean, belief.sd, belief.evidence, belief.observations
        row.independent_solves, row.assisted_solves, row.last_practiced_at, row.updated_at = belief.independent_solves, belief.assisted_solves, belief.last_practiced, now
        db.add(row)


def can_calibrate(user: User, problem: Problem) -> bool:
    """Only real accounts that allow anonymous pooling shape a curriculum problem's difficulty."""
    return (problem.owner_id is None and problem.source_type == "curriculum" and not user.is_demo and not user.is_synthetic
            and (user.preferences or {}).get("share_anonymous_outcomes") is not False)


def first_real_attempt(db, user_id: str, problem_id: str, evaluation_id: str | None) -> bool:
    """Whether this is the learner's first graded attempt at the problem that ran. Earlier syntax errors do not count,
    and neither do runs, hint requests or failures of the service. A problem solved before is never a first attempt."""
    earlier = db.scalar(select(Evaluation.id).where(
        Evaluation.user_id == user_id, Evaluation.problem_id == problem_id, Evaluation.kind == "submit", Evaluation.status == "completed",
        Evaluation.id != evaluation_id, Evaluation.verdict.notin_(["service_failure", "cancelled", "syntax_error"])).limit(1))
    return earlier is None


def helped_before(db, user_id: str, problem_id: str) -> bool:
    """Whether a hint about anything but a syntax slip has been shown on this problem. A pointer to a missing colon
    does not help solve the problem, so it does not stop the attempt counting as unassisted."""
    return db.scalar(select(Hint.id).where(Hint.user_id == user_id, Hint.problem_id == problem_id, Hint.delivery == "shown",
                                           or_(Hint.issue_key.is_(None), ~Hint.issue_key.startswith("syntax:"))).limit(1)) is not None


def already_calibrated(db, user_id: str, problem_id: str) -> bool:
    return db.scalar(select(SkillObservation.id).where(SkillObservation.user_id == user_id, SkillObservation.problem_id == problem_id, SkillObservation.calibrated_item.is_(True)).limit(1)) is not None


def recurring_mistake(db, user_id: str, issue_key: str, problem_id: str) -> dict[str, Any] | None:
    """The kind of mistake behind this issue, if this learner has already made it on another problem."""
    family = model.mistake_family(issue_key)
    if not family:
        return None
    row = db.get(LearnerMisconception, (user_id, family))
    others = [p for p in (row.problem_ids if row else []) if p != problem_id]
    if len(others) + 1 < model.POLICY["recurring_problems"]:
        return None
    return {"family": family, "label": model.MISTAKES[family], "other_problems": len(others)}


def record_mistake(db, user_id: str, issue_key: str, problem_id: str) -> None:
    family = model.mistake_family(issue_key)
    if not family:
        return
    now = datetime.now(UTC)
    row = db.get(LearnerMisconception, (user_id, family), with_for_update=True)
    if row is None:
        row = LearnerMisconception(user_id=user_id, family=family, occurrences=0, problem_ids=[], first_seen_at=now)
    row.occurrences += 1
    if problem_id not in row.problem_ids:
        row.problem_ids = [*row.problem_ids, problem_id][-20:]
    row.last_problem_id, row.last_seen_at = problem_id, now
    db.add(row)


def predictions(db, user: User, problems: list[Problem], overrides: dict[str, model.Belief] | None = None) -> dict[str, dict[str, Any]]:
    """Predicted chance of solving each problem alone, with the evidence behind each prediction."""
    known = set(catalogue(db))
    beliefs = load_beliefs(db, user.id)
    beliefs.update(overrides or {})
    now = datetime.now(UTC)
    out: dict[str, dict[str, Any]] = {}
    for problem in problems:
        weights = weights_for(problem, known)
        if not weights:
            continue
        current = {row["skill"]: beliefs.get(row["skill"]) or model.prior_belief(row["skill"], user.experience_level) for row in weights}
        chance, (low, high) = model.predict(weights, current, difficulty_of(problem), now)
        out[problem.id] = {"chance": round(chance, 3), "low": round(low, 3), "high": round(high, 3),
                           "evidence": round(sum(row["weight"] * current[row["skill"]].evidence for row in weights), 3),
                           "technique_evidence": round(next((current[row["skill"]].evidence for row in weights if row["skill"].startswith("tech.")), 0.0), 3)}
    return out


def apply_placement(db, user: User, results: list[tuple[str, bool]]) -> None:
    """Starting skill estimates from the placement check, with the guess-adjusted weight in app/tutoring/skills.py."""
    answers = [(PLACEMENT_SKILLS_BY_UNIT[unit], correct) for unit, correct in results if unit in PLACEMENT_SKILLS_BY_UNIT]
    if not answers:
        return
    before = load_beliefs(db, user.id)
    after = model.placement(before, answers, user.experience_level)
    changed = [after[s] for s in after if s not in before or after[s].mean != before[s].mean]
    save_beliefs(db, user.id, changed)
    for belief in changed:
        start = before.get(belief.skill) or model.prior_belief(belief.skill, user.experience_level)
        db.add(SkillObservation(user_id=user.id, problem_id=None, run_id=None, skill_id=belief.skill, outcome=round(model.sigmoid(belief.mean), 3), weight=model.POLICY["placement_weight"],
                                predicted=round(model.sigmoid(start.mean), 3), reason="placement_check", mean_before=start.mean, mean_after=belief.mean, sd_after=belief.sd))


def skills_report(db, user: User) -> dict[str, Any]:
    """The skills section of the profile: what this learner can solve, what is ready next, and mistakes that recur."""
    skills = catalogue(db)
    beliefs = load_beliefs(db, user.id)
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    for skill_id, belief in beliefs.items():
        skill = skills.get(skill_id)
        if not skill or belief.evidence <= 0:
            continue
        chance, low, high = model.skill_chance(belief, now)
        days = (now - belief.last_practiced).days if belief.last_practiced else None
        rows.append({
            "id": skill_id, "name": skill.name, "kind": skill.kind, "unit_id": skill.unit_id, "description": skill.description, "order": skill.order_index,
            "chance": round(chance, 3), "low": round(low, 3), "high": round(high, 3), "band": model.band(belief), "evidence": round(belief.evidence, 2), "observations": belief.observations,
            "independent_solves": belief.independent_solves, "assisted_solves": belief.assisted_solves, "last_practiced": belief.last_practiced, "days_since_practice": days,
            "review": model.band(belief) in ("proficient", "strong") and days is not None and days >= model.POLICY["review_after_days"],
        })
    rows.sort(key=lambda r: r["order"])
    secure = {r["id"] for r in rows if r["band"] in ("proficient", "strong")}
    practised = {r["id"] for r in rows}
    ready = [
        {"id": s.id, "name": s.name, "kind": s.kind, "unit_id": s.unit_id, "prerequisites": [skills[p].name for p in s.prerequisites if p in skills]}
        for s in sorted(skills.values(), key=lambda s: s.order_index)
        if s.kind in ("technique", "construct") and s.prerequisites and all(p in secure for p in s.prerequisites) and s.id not in secure
    ]
    ready.sort(key=lambda r: (r["id"] not in practised, 0))
    mistakes = [
        {"family": m.family, "label": model.MISTAKES.get(m.family, m.family), "problems": len(m.problem_ids), "occurrences": m.occurrences, "last_seen": m.last_seen_at,
         "recurring": len(m.problem_ids) >= model.POLICY["recurring_problems"]}
        for m in db.scalars(select(LearnerMisconception).where(LearnerMisconception.user_id == user.id).order_by(LearnerMisconception.last_seen_at.desc())).all()
    ]
    return {"method_version": model.POLICY["method_version"], "skills": rows, "ready_next": ready[:6], "review": [r for r in rows if r["review"]][:6], "mistakes": mistakes}
