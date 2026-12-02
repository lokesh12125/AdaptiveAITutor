#!/usr/bin/env python3
"""Check the learner skill model with simulated students whose true abilities are known.

Run from the repository root:
    backend/.venv/bin/python scripts/skills/simulate.py > docs/learner-model-simulation.md

This is a test of the method, not evidence about real learners. Simulated students answer the real curriculum's skill
map, so the question is whether the model's estimates and predictions track the truth when it is known, how fast,
and how much the diagnosis-guided blame and the difficulty calibration help. Two worlds are simulated:
- matched: success follows the same weighted-sum rule the model assumes, so this measures how well it can do at best
- weakest link: success depends mostly on the student's weakest skill on the problem, a rule the model does not
  assume, so this measures how it copes when its assumption is wrong
Problems are chosen in two orders:
- planner: units in curriculum order, and within the current unit the unsolved problem whose predicted chance is
  nearest 70%, moving on after a few solves, as the planner does. Predictions then cluster near 70% by design, which
  leaves little to discriminate, so this measures the model as it is used
- random: any unsolved problem, which spreads predictions out, so this measures how well the model ranks attempts
"""
from __future__ import annotations

import json
import math
import random
import statistics
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.tutoring import cognitive  # noqa: E402
from app.tutoring import skills as model  # noqa: E402

LEARNERS = 200
ATTEMPTS = 40
RETRIES = 3
UNIT_SOLVES = 4  # the planner moves to the next unit after this many solved problems in it
UNIT_ATTEMPTS = 10  # or after this many attempts in it
SEED = 20261128
# A failing attempt names the weakest skill's typical mistake, when the diagnosis has one for it.
ISSUE_FOR_SKILL = {skills[0]: prefix for prefix, skills, _ in model.BLAME if len(skills) == 1 and ":" in prefix and prefix.count(":") == 1}


def auc(scores: list[float], labels: list[int]) -> float:
    pairs = sorted(zip(scores, labels))
    ranks, i = [0.0] * len(pairs), 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        return float("nan")
    rank_sum = sum(rank for rank, (_, label) in zip(ranks, pairs) if label)
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def brier(scores: list[float], labels: list[int]) -> float:
    return statistics.fmean((s - y) ** 2 for s, y in zip(scores, labels))


def correlation(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 3:
        return float("nan")
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else float("nan")


def unit_order() -> list[str]:
    units = json.loads((ROOT / "content/units.json").read_text())
    return [u["id"] for u in sorted(units, key=lambda u: u["order"]) if not u.get("optional")]


def load_map() -> tuple[dict[str, list[dict]], dict[str, dict]]:
    mapping = yaml.safe_load((ROOT / "content/problem_skills.yaml").read_text())
    problems = {}
    for path in ("legacy.json", "authored.yaml", "bank.yaml"):
        text = (ROOT / "content/problems" / path).read_text()
        rows = yaml.safe_load(text)
        for row in rows:
            problems[row["slug"]] = row
    return mapping, {slug: {"unit": row["unit"], "label": row.get("difficulty")} for slug, row in problems.items() if slug in mapping}


def simulate(world: str, blame: bool, calibrate: bool, rng: random.Random, mapping: dict, problems: dict, order: str = "planner") -> dict:
    slugs = sorted(mapping)
    skills = sorted({row["skill"] for rows in mapping.values() for row in rows})
    true_b = {slug: model.item_prior(problems[slug]["label"]) + rng.gauss(0, 0.6) for slug in slugs}
    est_b = {slug: model.item_prior(problems[slug]["label"]) for slug in slugs}
    calibrations = dict.fromkeys(slugs, 0)
    predicted, actual, predicted_bkt, predicted_constant, predicted_start, predicted_truth = [], [], [], [], [], []
    individual_pairs: list[tuple[float, float]] = []
    units = unit_order()
    by_unit = {u: [s for s in slugs if problems[s]["unit"] == u] for u in units}
    first_try: list[tuple[float, float]] = []  # (predicted, true chance) on a problem's first attempt
    retries: list[tuple[float, float]] = []
    successes = 0
    attempts_total = 0
    truth_pairs: list[tuple[float, float]] = []
    construct_pairs: list[tuple[float, float]] = []
    now = datetime(2026, 11, 1, tzinfo=UTC)
    for _ in range(LEARNERS):
        experience = rng.choice(["new", "some", "intermediate", "advanced"])
        base = model.prior_belief("x", experience).mean
        theta = {skill: base + rng.gauss(0, 0.9) for skill in skills}
        beliefs: dict[str, model.Belief] = {}
        topic: dict[str, float] = {}
        done: set[str] = set()
        attempts = 0
        unit_index, unit_solves, unit_attempts = 0, 0, 0
        while attempts < ATTEMPTS:
            def chance(slug: str, beliefs: dict = beliefs, experience: str = experience, now: datetime = now) -> float:
                current = {row["skill"]: beliefs.get(row["skill"]) or model.prior_belief(row["skill"], experience) for row in mapping[slug]}
                return model.predict(mapping[slug], current, est_b[slug], now)[0]
            if order == "planner":
                # The planner's rule: in the current unit, the unsolved problem whose predicted chance is nearest 70%.
                if unit_solves >= UNIT_SOLVES or unit_attempts >= UNIT_ATTEMPTS or not [s for s in by_unit[units[unit_index]] if s not in done]:
                    unit_index, unit_solves, unit_attempts = min(unit_index + 1, len(units) - 1), 0, 0
                candidates = [s for s in by_unit[units[unit_index]] if s not in done] or [s for s in slugs if s not in done]
                slug = min(candidates, key=lambda s: abs(chance(s) - 0.7))
            else:
                slug = rng.choice([s for s in slugs if s not in done])
            weights = mapping[slug]
            done.add(slug)
            for retry in range(RETRIES):
                if attempts >= ATTEMPTS:
                    break
                if world == "matched":
                    p_true = model.sigmoid(sum(row["weight"] * theta[row["skill"]] for row in weights) - true_b[slug])
                else:
                    weakest = min(theta[row["skill"]] for row in weights)
                    average = sum(row["weight"] * theta[row["skill"]] for row in weights)
                    p_true = model.sigmoid(0.75 * weakest + 0.25 * average - true_b[slug])
                solved = rng.random() < p_true
                predicted_truth.append(p_true)
                current = {row["skill"]: beliefs.get(row["skill"]) or model.prior_belief(row["skill"], experience) for row in weights}
                p_model, _ = model.predict(weights, current, est_b[slug], now)
                unit = problems[slug]["unit"]
                mastery = topic.get(unit, cognitive.POLICY["bkt_prior"])
                p_bkt = mastery * (1 - cognitive.POLICY["bkt_slip"]) + (1 - mastery) * cognitive.POLICY["bkt_guess"]
                predicted.append(p_model)
                predicted_bkt.append(p_bkt)
                predicted_constant.append(0.6)
                # The starting point alone: onboarding answer and difficulty label, never updated.
                predicted_start.append(model.sigmoid(base - model.item_prior(problems[slug]["label"])))
                actual.append(int(solved))
                (first_try if retry == 0 else retries).append((p_model, p_true))
                if solved:
                    facts = model.AttemptFacts(category="accepted", issue_key="accepted", ratio=1.0, graded=True, same_code_as_previous=False, earlier_failures=retry)
                else:
                    weakest_skill = min(weights, key=lambda row: theta[row["skill"]])["skill"]
                    issue = ISSUE_FOR_SKILL.get(weakest_skill, "logic:general") if blame else "logic:general"
                    facts = model.AttemptFacts(category="wrong_answer", issue_key=issue, ratio=rng.uniform(0.1, 0.8), graded=True, same_code_as_previous=False, earlier_failures=retry)
                result = model.assess(facts, weights, beliefs, est_b[slug], experience, now=now)
                beliefs = result.beliefs
                topic[unit] = cognitive.bkt_update(mastery, solved, 1.0 if solved else 0.8)
                if calibrate and retry == 0:
                    est_b[slug] = model.calibrated_difficulty(est_b[slug], calibrations[slug], p_model, model.first_attempt_outcome("accepted" if solved else "partial"))
                    calibrations[slug] += 1
                attempts += 1
                unit_attempts += 1
                unit_solves += solved
                attempts_total += 1
                successes += solved
                now += timedelta(minutes=10)
                if solved:
                    break
        for skill, belief in beliefs.items():
            if belief.evidence >= model.POLICY["min_evidence_for_band"] and skill in theta:
                truth_pairs.append((theta[skill], belief.mean))
                individual_pairs.append((theta[skill] - base, belief.mean - base))
                if skill.startswith("core."):
                    construct_pairs.append((theta[skill], belief.mean))
    calibrated = [s for s in slugs if calibrations[s] >= 5]
    pairs = lambda rows: correlation([t for t, _ in rows], [e for _, e in rows])  # noqa: E731
    return {
        "auc_model": auc(predicted, actual), "auc_bkt": auc(predicted_bkt, actual), "auc_start": auc(predicted_start, actual), "auc_truth": auc(predicted_truth, actual),
        "brier_model": brier(predicted, actual), "brier_bkt": brier(predicted_bkt, actual), "brier_start": brier(predicted_start, actual),
        "brier_constant": brier(predicted_constant, actual), "brier_truth": brier(predicted_truth, actual), "success_rate": successes / attempts_total,
        "first_predicted": statistics.fmean(p for p, _ in first_try), "first_true": statistics.fmean(t for _, t in first_try),
        "retry_predicted": statistics.fmean(p for p, _ in retries), "retry_true": statistics.fmean(t for _, t in retries),
        "skill_recovery": pairs(truth_pairs), "individual_recovery": pairs(individual_pairs), "construct_recovery": pairs(construct_pairs), "skills_compared": len(truth_pairs),
        "difficulty_label_only": correlation([true_b[s] for s in calibrated], [model.item_prior(problems[s]["label"]) for s in calibrated]),
        "difficulty_calibrated": correlation([true_b[s] for s in calibrated], [est_b[s] for s in calibrated]), "problems_calibrated": len(calibrated),
    }


def main() -> int:
    mapping, problems = load_map()
    worlds, orders = ("matched", "weakest link"), ("planner", "random")
    rows = {}
    for world in worlds:
        for order in orders:
            rows[(world, order)] = simulate(world, blame=True, calibrate=True, rng=random.Random(SEED), mapping=mapping, problems=problems, order=order)
        rows[(world, "no blame")] = simulate(world, blame=False, calibrate=True, rng=random.Random(SEED), mapping=mapping, problems=problems)
        rows[(world, "no calibration")] = simulate(world, blame=True, calibrate=False, rng=random.Random(SEED), mapping=mapping, problems=problems)
    f = lambda x: "n/a" if x != x else f"{x:.3f}"  # noqa: E731
    print("# Learner model: simulation check\n")
    print(f"Generated by `scripts/skills/simulate.py` (seed {SEED}, method {model.POLICY['method_version']}): {LEARNERS} simulated students per run, "
          f"{ATTEMPTS} graded attempts each, up to {RETRIES} tries per problem, on the real skill map of all {len(mapping)} problems. "
          "Each student has a true ability per skill, and each problem a true difficulty that differs from its label. "
          "**This checks the method when the truth is known. It is not evidence about real learners.** How to read it is in docs/learner-model.md.\n")
    print("Worlds: in **matched**, success follows the weighted-sum rule the model assumes (its best case). In **weakest link**, success depends mostly on the "
          "student's weakest skill on the problem, which the model does not assume.\n")
    print(f"Orders: **planner** works through the units in order, picking the unsolved problem in the current unit whose predicted chance is nearest 70% and "
          f"moving on after {UNIT_SOLVES} solves or {UNIT_ATTEMPTS} attempts, as the real planner does. **random** picks any unsolved problem.\n")
    print("## Predicting the next attempt\n")
    print("AUC: how well each predictor ranks attempts that succeed above attempts that fail (0.5 is guessing). *Starting point only* uses the onboarding answer and "
          "the difficulty label and never updates. *True chance* is the simulated student's real chance, the best any predictor could do.\n")
    print("| World | Order | Skill model | Topic BKT | Starting point only | True chance | Share of the possible gain |")
    print("|---|---|---|---|---|---|---|")
    for world in worlds:
        for order in orders:
            r = rows[(world, order)]
            gain = (r["auc_model"] - r["auc_start"]) / (r["auc_truth"] - r["auc_start"])
            print(f"| {world} | {order} | {f(r['auc_model'])} | {f(r['auc_bkt'])} | {f(r['auc_start'])} | {f(r['auc_truth'])} | {gain:.0%} |")
    print("\nThe share of the possible gain is how much of the distance from the starting point to the true chance the skill model covers.\n")
    print("Brier score: the mean squared error of the predicted chance (lower is better). *Constant* always predicts 0.6.\n")
    print("| World | Order | Skill model | Topic BKT | Starting point only | Constant | True chance |")
    print("|---|---|---|---|---|---|---|")
    for world in worlds:
        for order in orders:
            r = rows[(world, order)]
            print(f"| {world} | {order} | {f(r['brier_model'])} | {f(r['brier_bkt'])} | {f(r['brier_start'])} | {f(r['brier_constant'])} | {f(r['brier_truth'])} |")
    print("\n## Is the predicted chance honest?\n")
    print("Mean predicted chance against the mean true chance. A positive gap means the model expects more success than happens.\n")
    print("| World | Order | First try: predicted | First try: true | Retries: predicted | Retries: true | Success rate |")
    print("|---|---|---|---|---|---|---|")
    for world in worlds:
        for order in orders:
            r = rows[(world, order)]
            print(f"| {world} | {order} | {f(r['first_predicted'])} | {f(r['first_true'])} | {f(r['retry_predicted'])} | {f(r['retry_true'])} | {f(r['success_rate'])} |")
    print("\n## Recovering each student's true skills\n")
    print("Correlation between true and estimated ability, for skills with enough evidence to show a band, under the planner order. *Beyond the starting point* "
          "correlates only what the model learned (estimate minus starting point) with the student's own difference from the starting point, so the onboarding "
          "answer gets no credit for it.\n")
    print("| World | All skills | Beyond the starting point | Python constructs | Skills compared |")
    print("|---|---|---|---|---|")
    for world in worlds:
        r = rows[(world, "planner")]
        print(f"| {world} | {f(r['skill_recovery'])} | {f(r['individual_recovery'])} | {f(r['construct_recovery'])} | {r['skills_compared']} |")
    print("\n## Recovering each problem's true difficulty\n")
    print("Correlation between true and estimated difficulty, for problems that at least 5 simulated students attempted, under the planner order.\n")
    print("| World | Label only | After calibration | Problems |")
    print("|---|---|---|---|")
    for world in worlds:
        r = rows[(world, "planner")]
        print(f"| {world} | {f(r['difficulty_label_only'])} | {f(r['difficulty_calibrated'])} | {r['problems_calibrated']} |")
    print("\n## What each part adds\n")
    print("The full model against the same model without one part, under the planner order. Without blame, every failure counts against every skill on the problem. "
          "The planner picks problems by the model's own predictions, so a variant also changes which problems are attempted: compare the share of the possible "
          "gain, not the raw AUC, because a planner that misses its target spreads the true chances out and makes every predictor's AUC look better.\n")
    print("| World | Variant | AUC | True chance AUC | Share of the possible gain | Brier | First-try gap | Retry gap | Beyond the starting point |")
    print("|---|---|---|---|---|---|---|---|---|")
    for world in worlds:
        for label, key in (("full model", "planner"), ("no diagnosis-guided blame", "no blame"), ("no difficulty calibration", "no calibration")):
            r = rows[(world, key)]
            gain = (r["auc_model"] - r["auc_start"]) / (r["auc_truth"] - r["auc_start"])
            print(f"| {world} | {label} | {f(r['auc_model'])} | {f(r['auc_truth'])} | {gain:.0%} | {f(r['brier_model'])} | {r['first_predicted'] - r['first_true']:+.3f} | "
                  f"{r['retry_predicted'] - r['retry_true']:+.3f} | {f(r['individual_recovery'])} |")
    print("\n## Limits of this check\n")
    print("- In the matched world the model's own assumption is true, so its numbers there are a best case. The weakest-link world shows what is lost when it is wrong.")
    print("- Simulated students do not learn during practice, receive no hints and make one kind of mistake per failure. A retry is a fresh draw at the same chance, "
          "which real retries are not, so the retry rows are a harsh case.")
    print("- Simulated skills are independent of each other. Real skills are likely to be correlated, which neither the simulation nor the model uses.")
    print("- Topic BKT here uses the system's fixed settings, as in production. Neither model was fitted to data.")
    print("- The real test is replaying real attempt sequences: the pilot study, or CodeNet's submission histories. See docs/learner-model.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
