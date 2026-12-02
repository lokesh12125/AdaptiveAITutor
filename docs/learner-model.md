# Learner model: what this learner can solve

Method `sk-1.0`. Code: `backend/app/tutoring/skills.py` (pure functions), `backend/app/skill_store.py` (storage), settings in the `skills:` section of `backend/app/tutoring/policy.yaml`. Simulation results: [learner-model-simulation.md](learner-model-simulation.md).

## Why it exists

Topic-level BKT gives one number per topic, such as "loops: 0.62". That number cannot say whether this learner will solve *this* loop problem. That depends on the technique the problem practises and the Python constructs it needs, and the learner may be good at one and weak at another.

The skill model answers a narrower and more useful question: **what is the chance this learner solves this problem alone, and how sure are we?** It needs no training data. It starts from the curriculum's own content and from the learner's onboarding answers, and it learns from every graded attempt.

Topic BKT still runs, and is still shown. DSDA switches to the skill model only once it has enough evidence. The planner uses its predictions from the start, but only to choose among problems of the same technique and level, and it skips practice only once there is enough evidence.

## The skill map

`scripts/skills/build_skill_map.py` writes two files that the seed loads, and that a teacher can review:

- `content/skills.yaml`: 116 skills and their prerequisites.
- `content/problem_skills.yaml`: the skills each of the 496 problems uses, with weights that add up to 1.

| Kind | Count | What it is | Where it comes from |
|---|---|---|---|
| Technique | 74 | The technique a problem practises, such as "Running totals" | One per practice group in the lessons |
| Construct | 22 | A Python construct the solution needs, such as loop boundaries, slicing, dictionaries or recursion | Python's `ast` module, reading each reference solution |
| Habit | 3 | Writing valid Python, handling unusual inputs, writing fast enough code | Never tagged on problems. Seen in syntax errors and in test categories |
| Topic | 17 | A fallback for a problem with no technique and no solution, such as a learner's own question | One per unit |

A problem's technique gets half the weight, and its most specific constructs (at most four) share the other half. For example, `sum-to-n` is Running totals 0.5, plus loop boundaries, building up a result and for loops at about 0.17 each.

A technique's prerequisites are the constructs that most of its problems need. A construct's prerequisites are written by hand in the builder. A test checks that there is no cycle. To change a problem's skills by hand, add it to `content/skill_overrides.yaml` and run the builder again.

Three constructs are never found in solutions, so they are not tagged: functions and return values (tagged only in the Functions unit), variables, and types. A diagnosis can still blame them.

## The model

**Ability.** Each learner has a belief about each skill: a mean and a standard deviation on a logit scale. 0 means an even chance on a typical medium problem.

**Starting point.** The mean comes from the onboarding answer: new −1.0, some −0.5, intermediate 0.0, advanced 0.7, unknown −0.5. The standard deviation starts at 1.0, which says "we do not know yet".

**Difficulty.** Each problem has a difficulty on the same scale. It starts from its label (easy −1, medium 0, hard +1) and is calibrated as learners attempt it (see below).

**Prediction.** The chance of solving a problem alone, with an 80% interval:

```
θ = Σ weight_k × mean_k                (over the problem's skills)
spread = √( Σ (weight_k × sd_k)² )
P(solve alone) = σ(θ − difficulty)
80% interval   = σ(θ ± 1.2816 × spread − difficulty)
```

**Update.** After an attempt, each skill it is evidence about gets a Laplace (Gaussian) update for a Bernoulli outcome. This is the online form of logistic regression used by rating systems such as Glicko, applied to skills. With p the predicted chance, s = σ(θ − difficulty), share the skill's weight on the problem and w how much the attempt counts:

```
information = w × (share × s(1−s))² / (p(1−p))
new variance = 1 / (1/sd² + information)
new mean     = mean + new variance × w × share × s(1−s) × (outcome − p) / (p(1−p))
```

The mean moves toward what was observed, by less as evidence accumulates, and the standard deviation narrows. It never goes below 0.12.

**Time away.** Uncertainty grows with time since a skill was last practised: the variance grows by 0.05² per day, up to the starting 1.0. The mean is not lowered. Claiming forgetting would need data on how fast these learners forget, and none exists. An old estimate is shown as less certain, not as lost.

**Placement check.** A placement answer updates the matching skills with weight 0.6 and difficulty −0.5. A right answer on a four-option question could be a guess, so the update uses a guessing floor of 0.25, which makes a right answer count for less than a wrong one.

## What counts as evidence

| Event | Skills it is evidence about | Outcome | Weight |
|---|---|---|---|
| A run, a hint request, or the same code as last time | None | | 0 |
| Syntax error | Writing valid Python only | 0 | 1.0 |
| Any other graded attempt | Writing valid Python | 1 | 0.3 |
| Solved alone | Every skill the problem uses | 1 | 1.0 × share |
| Solved after a hint at level 1, 2, 3 or 4 | Every skill the problem uses | 0.85, 0.7, 0.5, 0.35 | 1.0 × share |
| Failed, with a diagnosed cause | The blamed skills | 0 | 0.8 × share |
| | The problem's other skills | Never counted against them | Half |
| Failed, with no particular cause | Every skill the problem uses | 0 | 0.8 × share |
| Timeout or memory limit | As for a failure | | 0.6 × share |
| An unfinished function (stub) | As for a failure | | 0.3 × share |
| Unusual-input and large-input tests | Those two habits, by the share of those tests passed | | 0.5 |

Further rules:
- Each earlier failure on the same problem divides a new failure's weight by 1 + 0.5 × failures. Repeated attempts on one problem are not independent evidence.
- A learner's own added problem counts half, because its tests are less certain.
- **The model predicts solving, so a failure counts as a failure.** The share of tests passed is not treated as partial success. That would estimate the pass rate, which is always higher than the solve rate, and pull every estimate upward (see "What the simulation changed").

### Diagnosis-guided blame

The diagnosis decides which skill takes the blame for a failure. The table is `BLAME` in `skills.py`. Some examples:

| Diagnosis | Blamed skill | What the rest of the attempt still shows |
|---|---|---|
| Off by one | Loop boundaries | The approach was right (0.6) |
| Missing return, printing instead of returning | Functions and return values | 0.5 |
| Missing unusual inputs, or only the public examples pass | Handling unusual inputs | Nearly everything (0.8) |
| A while loop that never ends | While loops | 0.4 |
| Recursion with no stopping case | Recursion | 0.4 |
| IndexError, KeyError, NameError | Indexing, dictionaries, variables | 0.4 |
| A timeout only on the large-input tests | Efficiency | The idea is right (0.8) |

A skill the diagnosis did not blame is never counted against: its outcome is at least what the model already predicted. It can rise when the diagnosis shows the approach was right. For example, an off-by-one answer is evidence that the learner knows how to build a running total.

## Difficulty calibration

After a learner's **first graded attempt** at a problem, its difficulty moves by an Elo-style step. Two cases need care:
- An earlier syntax error does not use up the first attempt.
- If a hint about anything but syntax was shown before the attempt, it does not calibrate at all. A difficulty is about solving alone.

The step:

```
difficulty ← difficulty − step × (solved − predicted),   step = 0.4 / (1 + 0.05 × attempts so far)
```

`solved` is 1 or 0. A difficulty is defined by the chance of solving, so partial credit would make problems look easier than they are. The step shrinks as more learners calibrate a problem.

Only some attempts calibrate, for privacy and so one person cannot push a problem around:
- curriculum problems only, never a learner's own;
- real accounts only, never demo or synthetic ones;
- only learners who have not turned off "share anonymous outcomes";
- once per learner per problem, and never after the learner has solved it.

Reseeding the content keeps calibrated difficulties. Only the learner's own records hold identity. A problem stores just its difficulty and a count.

## Recurring mistakes

Twenty-four kinds of mistake are worth remembering across problems (`MISTAKES` in `skills.py`), such as loop boundaries off by one, printing instead of returning, or using a variable before giving it a value. Each learner has a count per kind and the problems it happened on. A general wrong answer is not a misconception, so it is not counted.

A mistake is **recurring** once it has happened on two different problems. DSDA then starts the hint at level 2 or higher (reason `RECURRING_MISTAKE`), unless it is a syntax error. The learner has seen this kind of problem before, so a vague nudge would waste their time.

## How the agents use it

| Agent | Use |
|---|---|
| Cognitive State | Updates the beliefs after every graded attempt. The trace records the chance before and after, the evidence, the blamed skills and any recurring mistake |
| DSDA (`dsda-2.3`) | Uses the chance on *this problem* as mastery once the problem's skills have at least 2.0 evidence. Before that it uses topic BKT. The decision records which one it used |
| Planner | Within a technique and level, picks the problem whose predicted chance is nearest 70%, which is hard enough to learn from but likely to succeed. It skips practice the learner can already do: every unsolved problem at that technique and level is predicted at 85% or more, and the technique has at least 2.0 evidence |
| Reflection, hint card | "Why this hint?" shows the chance of solving this problem alone, when DSDA used it, and says when a mistake has been seen before |

## What learners and teachers see

The profile's "What you can solve" section shows, for each skill with evidence:
- the chance on a typical problem as a point inside its 80% range;
- a band;
- the number of solves alone and with help;
- when the skill was last practised.

The band needs at least 1.5 evidence; before that it reads "not enough evidence". Bands:

| Band | Chance on a typical problem |
|---|---|
| Starting | Under 40% |
| Developing | 40–65% |
| Proficient | 65–85% |
| Strong | 85% or more |

A proficient or strong skill not practised for 21 days is marked "worth reviewing". The section also shows:
- **Ready to learn next:** skills whose prerequisites are all proficient or strong.
- **Mistakes that came back.**

A teacher sees the same section for each of their students. The plan card shows the estimated chance of solving the recommended problem alone.

## Privacy

- Skill estimates, every observation behind them, and recurring mistakes are personal data. They are included in the learner's export, and deleted with the account (cascading foreign keys).
- Difficulty calibration uses only the consented, anonymous outcomes described above.
- Nothing here compares one learner with another, or shows anyone else's code.

## What the simulation says

`scripts/skills/simulate.py` creates students whose true abilities are known, lets them work through the real skill map, and measures the model against the truth. Two worlds are simulated:
- **matched:** success follows the model's own weighted-sum rule;
- **weakest link:** success depends mostly on the weakest skill, which the model does not assume.

The full tables are in [learner-model-simulation.md](learner-model-simulation.md). In summary:

- **Ranking attempts.** The skill model ranks attempts better than topic BKT in every setting. When problems come in random order, its AUC is 0.73 against BKT's 0.58. It improves on its own starting point, but modestly: it covers 9–22% of the distance between the starting point and the true chance. Within 40 attempts each skill is seen only a few times, so there is little to learn from.
- **Under the planner, every predictor's AUC is low (0.58).** The true chance's AUC is only 0.71 there. The planner picks problems predicted near 70% on purpose, so the attempts it produces are hard to tell apart. This is the planner doing its job, not a failure of the model.
- **Honest chances.** The model's predicted chance is close to the truth on a problem's first try: within 0.02 in the matched world. Its Brier score beats topic BKT, the starting point and a constant in every setting. In the weakest-link world it is optimistic on first tries, by 0.05 under the planner and 0.09 in random order, because averaging skills cannot see one weak skill sinking a problem.
- **Recovering skills.** Estimated and true abilities correlate at about 0.64. The part the model learned beyond the onboarding answer correlates at about 0.45 with the student's own difference.
- **Difficulty calibration** raises the correlation between estimated and true difficulty from 0.51–0.60 (labels alone) to 0.82–0.85. It triples the share of the possible gain under the planner in the matched world (22% against 7%). Without it, retries are predicted far too optimistically: by 0.06 and 0.15 instead of 0.02 and 0.05.
- **Diagnosis-guided blame** improves what the model learns beyond the starting point a little: 0.45–0.46 with it, 0.42–0.43 without. It does not clearly improve prediction. The simulation's diagnosis can only point at the weakest skill. A real diagnosis knows more, such as that the approach was right, which the simulation cannot represent. Blame's main value is saying *which* skill to work on.

### What the simulation changed

The first version gave partial credit in two places:
- a failure counted as success in proportion to the share of tests passed;
- a failed first attempt calibrated difficulty as half its pass rate.

The model predicts solving, not passing tests, so both made the model expect more success than happened. The simulation showed it (seed 20261128, planner order unless stated):

| World | Before: first-try gap | After | Before: Brier | After |
|---|---|---|---|---|
| matched | +0.046 | +0.018 | 0.235 | 0.227 |
| matched, random order | +0.035 | +0.010 | 0.212 | 0.210 |
| weakest link | +0.085 | +0.049 | 0.253 | 0.243 |
| weakest link, random order | +0.122 | +0.093 | 0.216 | 0.207 |

Both now count a failure as a failure. Changes tried and not adopted, because they made no clear difference:
- a Bayesian step size for difficulty;
- skipping non-blamed skills entirely;
- equal weight for failures and solves;
- widening predictions for uncertainty.

## Limits

- **The settings are reasoned, not fitted.** Starting means, weights, floors and steps were chosen by argument and checked by simulation. With real data they should be fitted.
- **The model averages skills.** A problem may really need every one of its skills. The weakest-link world shows the cost: about 0.05 of optimism on first tries.
- **Skills are treated as independent.** Real skills are probably correlated: a learner good at loops is likely good at conditionals. A model with a general ability plus per-skill differences would learn faster then. Setting how much is general and how much is per skill needs data.
- **No forgetting model.** Uncertainty grows with time away, but the estimate itself does not drop.
- **Shared development databases are not clean.** Test and audit accounts are real accounts, so they calibrate difficulty in the development database. Use a fresh database for any study.
- **The skill map is automatic.** Constructs come from reference solutions, so a problem solvable in several ways is tagged by one of them. Teachers can override any problem.

## Testing it on real data

The model logs everything a replay needs. Each `SkillObservation` row stores the predicted chance before the attempt, the outcome, the weight and the reason.

1. **Pilot study.** For each learner's first graded attempt at each problem, compare the predicted chance with the outcome:
   - AUC, Brier score and a calibration curve;
   - against topic BKT and against the starting point alone.

   Report it per unit and over time.
2. **Public submission histories**, such as Project CodeNet:
   - Map the problems to skills with the same AST rules.
   - Replay each user's attempts in time order.
   - Fit the settings by maximum likelihood on part of the users, and test on the rest.
   - Check whether adding a general ability improves held-out prediction.

   Check the dataset's licence and terms first.
3. **Then** replace reasoned settings with fitted ones, keep the method version in every record, and report both.

## Tests

- `backend/tests/test_skill_model.py`: 20 pure tests. They cover starting points, updates, blame, syntax-only evidence, habits, runs and hints adding nothing, weights for hints, repeats and imported problems, uncertainty narrowing and widening, bands, difficulty calibration and placement. They also check the map: weights add to 1, no prerequisite cycle, and every blamed skill exists.
- `backend/tests/test_skill_pipeline.py`: 16 tests through the real pipeline. They cover:
  - storage and blame;
  - calibration rules: once, not after a hint, not used up by a syntax slip, never for demo or opted-out accounts;
  - recurring mistakes reaching DSDA, and DSDA switching to the skill estimate;
  - placement, profile and export, and account deletion;
  - the planner's use of predictions.
- `frontend/e2e/learner.spec.ts`: the profile and teacher views show the skills, ranges and recurring mistakes, and the plan card shows the chance.
