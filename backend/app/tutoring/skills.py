"""Learner skill model (method sk-1.0): what this learner can solve, skill by skill, and how sure we are.

It needs no training data. It starts from the curriculum's skill map (content/skills.yaml, content/problem_skills.yaml)
and from the learner's onboarding answers, and updates after every graded attempt. See docs/learner-model.md.

The model
- Each learner has an ability per skill, held as a belief: a mean and a standard deviation on a logit scale, where 0
  means an even chance on a typical medium problem. Each problem has a difficulty on the same scale, which starts from
  its easy, medium or hard label and is calibrated as learners attempt it (an Elo-style update).
- The chance of solving a problem alone is sigmoid(sum of weight x ability over its skills - difficulty).
- After an attempt, each skill's belief gets a Bayesian (Laplace) update for a Bernoulli outcome: the mean moves toward
  what was observed, by an amount that shrinks as evidence grows, and the standard deviation narrows. This is the
  online form of logistic regression used by rating systems such as Glicko, applied to skills.
- The diagnosis decides which skill takes the blame. An off-by-one mistake is evidence about loop boundaries, not about
  the technique, so the technique gets a weaker, partly positive observation. A syntax error is evidence only about
  writing valid Python. Failing only the unusual-input tests is evidence about that habit. Failing only on large input
  says the learner has the idea but not a fast enough approach.
- Uncertainty grows with time away from a skill, so an old estimate is reported as less certain rather than as forgotten.

Everything here is a pure function of its inputs. The graph node loads the inputs, and finalize stores the results.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

POLICY = yaml.safe_load((Path(__file__).parent / "policy.yaml").read_text())["skills"]
SYNTAX, EDGE, EFFICIENCY = "habit.syntax", "habit.edge-cases", "habit.efficiency"
EDGE_CATEGORIES = {"empty input", "single item", "zero", "negative numbers", "all the same", "one"}
LARGE_CATEGORIES = {"large input", "efficiency check"}
FAILURE_CATEGORIES = {"wrong_answer", "partial", "runtime", "missing_function"}
RESOURCE_CATEGORIES = {"timeout", "memory", "output_limit"}

# (issue key prefix, skills a mistake of this kind shows a gap in, outcome floor for the problem's other skills).
# The floor says how much the rest of the attempt still shows: an off-by-one answer used the right approach.
# Checked in order, so specific causes come before their general family.
BLAME: list[tuple[str, tuple[str, ...], float]] = [
    ("logic:off_by_one", ("core.loop-boundaries",), 0.6),
    ("logic:missing_return", ("core.functions-return",), 0.5),
    ("logic:print_instead_of_return", ("core.functions-return",), 0.5),
    ("logic:returned_none_on_path", ("core.functions-return",), 0.5),
    ("logic:wrong_return_type", ("core.types-conversion",), 0.5),
    ("logic:early_return_in_loop", ("core.for-loops",), 0.5),
    ("logic:edge_case", (EDGE,), 0.8),
    ("logic:public_examples_pass", (EDGE,), 0.8),
    ("logic:wrong_order", ("core.sorting",), 0.6),
    ("logic:text_format", ("core.strings",), 0.7),
    ("logic:stdout_mismatch", ("core.input-output",), 0.5),
    ("timeout:loop_no_progress", ("core.while-loops",), 0.4),
    ("timeout:recursion_no_base", ("core.recursion",), 0.4),
    ("resource:output", ("core.while-loops",), 0.4),
    ("structure:missing_function", ("core.functions-return",), 0.3),
    ("runtime:IndexError:pop_empty", (EDGE, "core.lists"), 0.5),
    ("runtime:IndexError", ("core.indexing-slicing",), 0.4),
    ("runtime:KeyError", ("core.dictionaries",), 0.4),
    ("runtime:TypeError:unhashable", ("core.dictionaries",), 0.4),
    ("runtime:TypeError:immutable", ("core.strings",), 0.4),
    ("runtime:TypeError:wrong_arguments", ("core.functions-return",), 0.4),
    ("runtime:TypeError:none_value", ("core.functions-return",), 0.4),
    ("runtime:TypeError", ("core.types-conversion",), 0.4),
    ("runtime:AttributeError:none_attribute", ("core.functions-return",), 0.4),
    ("runtime:AttributeError", ("core.types-conversion",), 0.4),
    ("runtime:ValueError:empty_min_max", (EDGE,), 0.5),
    ("runtime:ValueError:int_literal", ("core.types-conversion",), 0.4),
    ("runtime:ValueError", ("core.lists",), 0.4),
    ("runtime:ZeroDivisionError", (EDGE,), 0.5),
    ("runtime:RecursionError", ("core.recursion",), 0.4),
    ("runtime:NameError", ("core.variables",), 0.4),
    ("runtime:UnboundLocalError", ("core.variables",), 0.4),
]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x))))


@dataclass
class Belief:
    skill: str
    mean: float
    sd: float
    evidence: float = 0.0
    observations: int = 0
    independent_solves: int = 0
    assisted_solves: int = 0
    last_practiced: datetime | None = None

    def effective_sd(self, now: datetime | None = None) -> float:
        """Uncertainty grows with time away, up to the prior's. The mean is not assumed to drop: that would need data."""
        if self.last_practiced is None:
            return self.sd
        days = max(0.0, ((now or datetime.now(UTC)) - self.last_practiced).total_seconds() / 86400)
        return min(POLICY["prior_sd"], math.sqrt(self.sd ** 2 + (POLICY["sd_growth_per_day"] ** 2) * days))


@dataclass
class Observation:
    skill: str
    outcome: float
    weight: float  # how much this attempt counts, already multiplied by the skill's share
    reason: str
    predicted: float = 0.0
    mean_before: float = 0.0
    sd_before: float = 0.0
    mean_after: float = 0.0
    sd_after: float = 0.0


@dataclass
class AttemptFacts:
    """What the model needs about one attempt. The graph node fills it from the database."""
    category: str
    issue_key: str
    ratio: float  # share of tests passed
    graded: bool
    same_code_as_previous: bool
    max_hint_level: int = 0  # highest hint level shown since the problem was last solved
    earlier_failures: int = 0  # graded failures on this problem since it was last solved
    source_type: str = "curriculum"
    test_results: list[tuple[str, bool]] = field(default_factory=list)  # (test category, passed) for every test


@dataclass
class Assessment:
    method_version: str
    problem_skills: list[dict[str, Any]]
    difficulty: float
    predicted_before: float
    predicted: float
    interval: tuple[float, float]
    evidence: float  # evidence behind the prediction for this problem, weighted by the problem's skills
    observations: list[Observation]
    blamed: list[str]
    updated: bool
    explanation: str
    beliefs: dict[str, Belief]


def prior_belief(skill: str, experience: str | None) -> Belief:
    means = POLICY["prior_mean_by_experience"]
    return Belief(skill=skill, mean=means.get(experience or "unknown", means["unknown"]), sd=POLICY["prior_sd"])


def item_prior(label: str | None) -> float:
    return POLICY["item_rating_by_label"].get(label or "medium", 0.0)


def effective_ability(weights: list[dict[str, Any]], beliefs: dict[str, Belief]) -> float:
    return sum(row["weight"] * beliefs[row["skill"]].mean for row in weights)


def predict(weights: list[dict[str, Any]], beliefs: dict[str, Belief], difficulty: float, now: datetime | None = None) -> tuple[float, tuple[float, float]]:
    """Chance of solving alone, with an 80% interval from the skills' uncertainty."""
    theta = effective_ability(weights, beliefs)
    spread = math.sqrt(sum((row["weight"] * beliefs[row["skill"]].effective_sd(now)) ** 2 for row in weights))
    z = POLICY["interval_z"]
    return sigmoid(theta - difficulty), (sigmoid(theta - z * spread - difficulty), sigmoid(theta + z * spread - difficulty))


def skill_chance(belief: Belief, now: datetime | None = None) -> tuple[float, float, float]:
    """Chance on a typical medium problem using this skill, with an 80% interval."""
    sd, z = belief.effective_sd(now), POLICY["interval_z"]
    return sigmoid(belief.mean), sigmoid(belief.mean - z * sd), sigmoid(belief.mean + z * sd)


def band(belief: Belief) -> str:
    if belief.evidence < POLICY["min_evidence_for_band"]:
        return "not_enough_evidence"
    chance = sigmoid(belief.mean)
    return "starting" if chance < 0.4 else "developing" if chance < 0.65 else "proficient" if chance < 0.85 else "strong"


def update(belief: Belief, share: float, attempt_weight: float, outcome: float, theta_minus_b: float, guess: float = 0.0, now: datetime | None = None) -> Belief:
    """Laplace (Gaussian) update of one skill's belief for a Bernoulli outcome.

    P(success) = guess + (1 - guess) * sigmoid(theta - b), where theta includes this skill with weight `share`. The
    score and the Fisher information of that likelihood give the new mean and variance. With guess = 0 this is the
    familiar step of mean += variance x share x (outcome - p). Outcomes between 0 and 1 are treated the same way.
    """
    s = sigmoid(theta_minus_b)
    p = guess + (1 - guess) * s
    p = min(max(p, 1e-6), 1 - 1e-6)
    slope = (1 - guess) * s * (1 - s)
    information = attempt_weight * (share * slope) ** 2 / (p * (1 - p))
    variance = 1.0 / (1.0 / belief.effective_sd(now) ** 2 + information)
    score = attempt_weight * share * slope * (outcome - p) / (p * (1 - p))
    sd = max(POLICY["min_sd"], math.sqrt(variance))
    return Belief(skill=belief.skill, mean=belief.mean + variance * score, sd=sd, evidence=belief.evidence + attempt_weight * share,
                  observations=belief.observations + 1, independent_solves=belief.independent_solves, assisted_solves=belief.assisted_solves,
                  last_practiced=now or datetime.now(UTC))


def blame_for(issue_key: str) -> tuple[tuple[str, ...], float]:
    for prefix, skills, floor in BLAME:
        if issue_key == prefix or issue_key.startswith(prefix + ":"):
            return skills, floor
    return (), 0.0


def credit(facts: AttemptFacts, weights: list[dict[str, Any]]) -> list[tuple[str, float, float, str]]:
    """Which skills this attempt is evidence about: (skill, outcome, weight, reason). The weight includes the skill's share."""
    if not facts.graded or facts.same_code_as_previous:
        return []
    shares = {row["skill"]: row["weight"] for row in weights}
    untagged = POLICY["untagged_weight"]
    factor = POLICY["imported_factor"] if facts.source_type == "imported" else 1.0
    out: list[tuple[str, float, float, str]] = []
    if facts.category == "syntax":
        return [(SYNTAX, 0.0, POLICY["syntax_error_weight"] * factor, "syntax_error")]
    out.append((SYNTAX, 1.0, POLICY["syntax_ok_weight"] * factor, "code_parsed"))

    weights_by_kind = POLICY["attempt_weight"]
    if facts.category == "accepted":
        outcome = POLICY["solve_outcome_by_hint_level"][min(facts.max_hint_level, 4)]
        reason = "solved_alone" if facts.max_hint_level == 0 else f"solved_after_level_{facts.max_hint_level}_hint"
        out += [(skill, outcome, weights_by_kind["solved"] * share * factor, reason) for skill, share in shares.items()]
    elif facts.category in FAILURE_CATEGORIES | RESOURCE_CATEGORIES:
        base = weights_by_kind["resource_limit" if facts.category in RESOURCE_CATEGORIES else "logic_failure"]
        if facts.issue_key == "logic:not_implemented":
            base = weights_by_kind["not_implemented"]
        base = base * factor / (1 + POLICY["repeat_failure_decay"] * facts.earlier_failures)
        blamed, floor = blame_for(facts.issue_key)
        only_large_failed = bool(facts.test_results) and all(passed or category in LARGE_CATEGORIES for category, passed in facts.test_results) \
            and any(category in LARGE_CATEGORIES and not passed for category, passed in facts.test_results)
        if facts.issue_key.startswith("timeout:general") and only_large_failed:
            blamed, floor = (EFFICIENCY,), 0.8
        if blamed:
            for skill in blamed:
                out.append((skill, 0.0, base * shares.get(skill, untagged), f"blamed:{facts.issue_key}"))
            other = POLICY["other_skills_factor"]
            out += [(skill, max(facts.ratio, floor), base * share * other, f"not_blamed:{facts.issue_key}") for skill, share in shares.items() if skill not in blamed]
        else:
            # The model predicts solving, so a failed attempt is a failure for every skill the problem uses. Counting
            # the share of tests passed as partial success would estimate the pass rate instead, which is always
            # higher, and bias every estimate upward. Near misses with a known cause are handled by the blame above.
            out += [(skill, 0.0, base * share, f"failed:{facts.issue_key}") for skill, share in shares.items()]
    else:
        return out

    # The two habits, from the tests that were written to probe them.
    for habit, categories in ((EDGE, EDGE_CATEGORIES), (EFFICIENCY, LARGE_CATEGORIES)):
        results = [passed for category, passed in facts.test_results if category in categories]
        if results and not any(skill == habit for skill, _, _, _ in out):
            out.append((habit, sum(results) / len(results), POLICY["test_category_weight"] * factor, "test_categories"))
    return out


def assess(facts: AttemptFacts, weights: list[dict[str, Any]], beliefs: dict[str, Belief], difficulty: float, experience: str | None, now: datetime | None = None) -> Assessment:
    """Update the beliefs for one attempt. Returns the new beliefs and what changed, without touching storage."""
    now = now or datetime.now(UTC)
    current = {skill: beliefs.get(skill) or prior_belief(skill, experience) for skill in {row["skill"] for row in weights} | set(beliefs)}
    before, _ = predict(weights, current, difficulty, now)
    observations: list[Observation] = []
    theta_before = effective_ability(weights, current)
    shares = {row["skill"]: row["weight"] for row in weights}
    for skill, outcome, attempt_weight, reason in credit(facts, weights):
        belief = current.get(skill) or prior_belief(skill, experience)
        if skill in shares:
            share, theta_minus_b = shares[skill], theta_before - difficulty
        else:
            share, theta_minus_b = 1.0, belief.mean - difficulty
        weight = attempt_weight / share if share else 0.0  # credit() already applied the share; update() applies it again
        if reason.startswith("not_blamed:"):
            # The diagnosis put the mistake elsewhere, so this attempt never counts against a skill it did not blame.
            outcome = max(outcome, sigmoid(theta_minus_b))
        new = update(belief, share, weight, outcome, theta_minus_b, now=now)
        if facts.category == "accepted" and skill in shares:
            new.independent_solves = belief.independent_solves + (facts.max_hint_level == 0)
            new.assisted_solves = belief.assisted_solves + (facts.max_hint_level > 0)
        observations.append(Observation(skill=skill, outcome=round(outcome, 3), weight=round(attempt_weight, 3), reason=reason, predicted=round(sigmoid(theta_minus_b), 3),
                                        mean_before=round(belief.mean, 4), sd_before=round(belief.effective_sd(now), 4), mean_after=round(new.mean, 4), sd_after=round(new.sd, 4)))
        current[skill] = new
    after, interval = predict(weights, current, difficulty, now)
    evidence = sum(row["weight"] * current[row["skill"]].evidence for row in weights)
    blamed = sorted({o.skill for o in observations if o.reason.startswith("blamed:")})
    return Assessment(method_version=POLICY["method_version"], problem_skills=weights, difficulty=difficulty, predicted_before=round(before, 3), predicted=round(after, 3),
                      interval=(round(interval[0], 3), round(interval[1], 3)), evidence=round(evidence, 3), observations=observations, blamed=blamed,
                      updated=bool(observations), explanation=_explain(facts, observations, blamed), beliefs=current)


def calibrated_difficulty(difficulty: float, attempts: int, predicted: float, outcome: float) -> float:
    """Elo-style step for a problem's difficulty after one learner's first real attempt. Smaller as attempts accumulate."""
    step = POLICY["item_step"] / (1 + POLICY["item_step_decay"] * attempts)
    return difficulty - step * (outcome - predicted)


def first_attempt_outcome(category: str) -> float:
    """Solved or not. A difficulty is defined by the chance of solving, so partial credit would make problems look easier than they are."""
    return 1.0 if category == "accepted" else 0.0


def placement(beliefs: dict[str, Belief], answers: list[tuple[list[str], bool]], experience: str | None, now: datetime | None = None) -> dict[str, Belief]:
    """Starting estimates from the placement check. A right answer on a four-option question may be a guess, so it counts less."""
    current = dict(beliefs)
    for skills, correct in answers:
        for skill in skills:
            belief = current.get(skill) or prior_belief(skill, experience)
            current[skill] = update(belief, 1.0, POLICY["placement_weight"], 1.0 if correct else 0.0, belief.mean - POLICY["placement_difficulty"], guess=POLICY["placement_guess"], now=now)
    return current


def _explain(facts: AttemptFacts, observations: list[Observation], blamed: list[str]) -> str:
    if not facts.graded:
        return "Runs and hint requests are not graded attempts, so no skill estimate changed."
    if facts.same_code_as_previous:
        return "This is the same code as the last submission, so it adds no new evidence."
    if facts.category == "syntax":
        return "A syntax error says something about writing valid Python, and nothing about the technique, so only that estimate changed."
    if facts.category == "accepted":
        return "Solved alone, which counts fully for every skill this problem uses." if facts.max_hint_level == 0 else \
            f"Solved after a level {facts.max_hint_level} hint, which counts for less than solving alone."
    if blamed:
        return "The diagnosed mistake points to particular skills, so those took the blame, and the problem's other skills counted for less."
    return "Counted as a failed attempt for every skill this problem uses, because the diagnosis did not point to a particular one."


# Kinds of mistake worth remembering across problems, with a name a learner can read. Anything else (a general wrong
# answer, an unfinished function) is not a misconception, so it is not counted.
MISTAKES: dict[str, str] = {
    "logic:off_by_one": "Loop boundaries off by one",
    "logic:missing_return": "Forgetting to return the result",
    "logic:print_instead_of_return": "Printing instead of returning",
    "logic:early_return_in_loop": "Returning inside the loop",
    "logic:returned_none_on_path": "A path through the code that returns nothing",
    "logic:edge_case": "Missing unusual inputs",
    "logic:wrong_order": "Results in the wrong order",
    "logic:text_format": "Spacing or capital letters in text",
    "logic:wrong_return_type": "Returning the wrong kind of value",
    "timeout:loop_no_progress": "A while loop whose condition never changes",
    "timeout:recursion_no_base": "Recursion without a stopping case",
    "runtime:UnboundLocalError:used_before_assignment": "Using a variable before giving it a value",
    "runtime:NameError:used_before_assignment": "Using a variable before giving it a value",
    "runtime:NameError:misspelled": "Misspelled names",
    "runtime:NameError:missing_import": "Forgetting an import",
    "runtime:IndexError": "Reaching past the end of a list or text",
    "runtime:KeyError": "Looking up a key that is not there",
    "runtime:TypeError:mix_text_number": "Mixing text and numbers",
    "runtime:TypeError:none_value": "Using a value that is None",
    "syntax:missing_colon": "A missing colon after if, for, while or def",
    "syntax:indentation": "Indentation",
    "syntax:unbalanced_bracket": "Unclosed brackets",
    "syntax:assignment_vs_comparison": "= where == was meant",
    "syntax:unterminated_string": "Unclosed quotes",
}


def mistake_family(issue_key: str) -> str | None:
    """The remembered kind of mistake for an issue key, such as runtime:IndexError for runtime:IndexError:bad_index."""
    if issue_key in MISTAKES:
        return issue_key
    parts = issue_key.split(":")
    general = ":".join(parts[:2])
    if general == "runtime:UnboundLocalError":
        return "runtime:UnboundLocalError:used_before_assignment"
    return general if general in MISTAKES else None
