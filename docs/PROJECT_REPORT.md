# ExplainGrade-AI — Project Report

**AI-driven answer evaluation for placement preparation**
Final-year Generative AI course project

---

## Abstract

Students preparing for campus placements practise answering technical and HR interview
questions, but rarely get prompt, detailed and *fair* feedback on written answers. ExplainGrade-AI
is a web application in which a teacher sets a question, a student writes an answer, and a large
language model (LLM) evaluates it as a strict examiner would. The evaluation uses a fixed,
weighted seven-criterion rubric, rule-based verdicts with score caps, embedding-based screening for
off-topic and copied answers, several independent LLM gradings merged by median, and verification
that every quote the grader cites really appears in the answer. Teachers can review and override
any grade, and their decisions feed back into later gradings. The system never fabricates a
score: when no LLM is available it reports the failure. The application has a FastAPI backend, a
React + TypeScript frontend, SQLite/PostgreSQL storage and a Docker deployment, and is covered by
270 automated tests, and ships with a hardened Docker deployment (nginx, optional automatic HTTPS) and an administrator self-check.

---

## 1. Problem statement

Written answers to interview questions ("What is a deadlock?", "Explain normalisation",
"Tell me about a conflict you resolved") are hard to grade at scale. Manual grading is slow and
inconsistent between graders. Simple automatic approaches fail in predictable ways:

| Approach | Typical failure |
|---|---|
| Keyword matching | Rewards keyword stuffing; misses correct answers phrased differently |
| Embedding similarity to a model answer | Any on-topic answer scores high, including wrong ones |
| A single LLM prompt ("grade this out of 10") | Scores drift between runs; long, confident answers are over-rewarded; the model can be manipulated by text in the answer; reasons are not checked |

This project measured the second failure in its own earlier version: with similarity weighted at
40% of the score, a factually *incorrect* on-topic answer could not score below 3.4/10, and the
keyword fallback gave a keyword-stuffed answer 6.8/10.

**Goal:** evaluate each answer accurately and fairly, explain the score, and make it easy for a
teacher to verify and correct it.

## 2. Objectives

1. Score answers on transparent, weighted criteria, and show the arithmetic.
2. Classify answers as correct, partially correct, incomplete, incorrect, irrelevant, generic or
   copied, and stop wrong or irrelevant answers from scoring well.
3. Give actionable feedback: strengths, weaknesses, missing key points, improvements, model answer.
4. Detect invalid input, off-topic answers, copying and prompt-injection attempts.
5. Keep a teacher in control: review queue, overrides with reasons, configurable answer keys.
6. Never present a fabricated result; report failures clearly.
7. Deliver a polished, responsive, accessible web application with student and teacher workspaces.

## 3. Proposed solution

### 3.1 Architecture

```mermaid
flowchart LR
    subgraph Browser
      UI[React app<br/>student & teacher workspaces]
    end
    UI -- JSON over HTTPS<br/>bearer token --> API[FastAPI]
    API --> SVC[Assessment service<br/>questions · assignments · attempts]
    SVC --> PIPE[Evaluation pipeline<br/>10 agents]
    PIPE --> EMB[Sentence embeddings<br/>MiniLM]
    PIPE --> RAG[FAISS reference<br/>collections]
    PIPE --> LLM[LLM router<br/>Gemini · OpenAI · Claude]
    API --> DB[(SQLite / PostgreSQL<br/>Alembic migrations)]
    API --> JOBS[Job queue + worker<br/>whole-class grading]
```

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, React Router | Role-based workspaces, result visualisation |
| API | FastAPI, Pydantic | Validation, auth, routing, error mapping |
| Services | Python | Question bank, assignments, attempts, progress, exams |
| AI pipeline | Agent pipeline over LLM providers | Screening, grading, evidence checks, feedback |
| Storage | SQLAlchemy, Alembic | Users, questions, assignments, attempts, evaluations, jobs |
| Deployment | Docker Compose, nginx, GitHub Actions | Postgres, API, worker, web; CI |

### 3.2 The evaluation pipeline

| # | Agent | What it does |
|---|---|---|
| 1 | Integrity Guard | Pattern scan for text aimed at the grader ("give me full marks", fake tags) |
| 2 | Embedding | Cosine similarity question↔answer and reference↔answer |
| 3 | Screening | Length limits, gibberish, off-topic, copy-from-reference, copy-from-peer |
| 4 | Retriever | Relevant passages from the teacher's reference documents (RAG) |
| 5 | Teacher Examples | Teacher-reviewed answers to the same question (few-shot) |
| 6 | Concept Extraction | Concept coverage against the model answer and key points |
| 7 | Rubric Evaluation | LLM grades every criterion and key point, 3 times in parallel |
| 8 | Evidence Verification | Checks each quoted piece of evidence against the answer |
| 9 | Feedback | Breakdown, verdict, cap, confidence, review flags, feedback |
| 10 | Report | Assembles and stores the result |

## 4. AI approach

### 4.1 The rubric

| Criterion | Weight | Measures |
|---|---|---|
| Correctness | 30% | Technical accuracy of the claims |
| Completeness | 20% | Coverage of the expected key points |
| Technical depth | 15% | Explains why/how, not only what |
| Relevance | 10% | Answers the question asked |
| Clarity | 10% | Organisation and readability |
| Examples | 10% | Concrete examples, use cases, code |
| Originality | 5% | Own words, not copied or generic |

`total = Σ(weight × score) / Σ weights` on a 0–10 scale; `marks = total / 10 × max marks`.
Correctness and completeness together carry half the weight, so style cannot compensate for
substance. Teachers may change the weights per question.

### 4.2 Verdict rules and caps

The verdict is computed by deterministic rules on the criterion scores (the LLM's suggested
verdict is one input), in this order: invalid → irrelevant (off-topic or relevance ≤ 2) →
incorrect (correctness ≤ 3) → generic (little depth, examples or completeness) → copied →
correct (total ≥ 8, correctness ≥ 8, completeness ≥ 7) → incomplete (correctness ≥ 6,
completeness ≤ 4) → partially correct. Caps then bound the total: invalid 0, irrelevant 1/10,
incorrect 3/10, generic 4/10. Rules rather than free LLM judgement make verdicts reproducible
and explainable.

### 4.3 Prompting the LLM as an examiner

The system prompt defines each criterion, the key-point statuses, the verdicts, and rules such
as *do not give credit for vague statements* and *a long answer is not a better answer*. The
prompt contains tagged sections (question, context, model answer, key points, teacher notes,
reference material, graded examples, student answer). The student answer is escaped so that it
cannot close its tag, and the model is told to treat it as data and to report manipulation.

Output is **schema-enforced structured JSON** (native JSON-schema / structured-output modes of
each provider) and validated with Pydantic; a malformed reply is retried once. If there is no
model answer, the LLM derives the key points itself and writes a model answer.

### 4.4 Consensus of independent gradings

Each answer is graded three times in parallel (`GRADING_SAMPLES`). Each criterion takes the
**median** score, the verdict a majority vote, and key points a majority status. The spread
between gradings is reported, and a large spread sends the answer to teacher review. This reduces
the run-to-run variance of a single LLM call.

### 4.5 Evidence verification

For each criterion the grader must quote the answer. Quotes are matched against the answer while
ignoring case, whitespace, quote style and small typos. Correctness, completeness, depth and
examples cannot keep a high score on a quote that is not in the answer, which removes a common
LLM failure: confident reasons that refer to text that does not exist. Verified quotes are
highlighted for the student.

### 4.6 Screening with embeddings and n-grams

Thresholds were chosen from cosine similarities measured with the MiniLM model on this project's
questions:

| Answer type | Question↔answer cosine |
|---|---|
| Gibberish | ≈ 0.04 |
| Irrelevant (unrelated topic) | ≈ 0.06 |
| A different computer-science topic | ≈ 0.18 |
| Correct answer in different words | ≈ 0.46 |
| On-topic answers | 0.72 – 0.91 |

Below 0.12 the answer is marked irrelevant without calling the LLM (saving cost); between 0.12 and
0.25 the LLM is warned that the answer may be off-topic. Copying is detected by 3-word-phrase
containment: ≥ 75% of the answer's phrases in the model answer, or ≥ 45% shared with a
classmate's answer after excluding phrases from the model answer.

### 4.7 Learning from teachers

Teacher-reviewed answers to the same question are inserted as graded examples in later prompts,
so the grader follows that teacher's standard. Reviews are also training data for an optional
calibration (ridge regression), which is applied only if leave-one-out cross-validation shows it
beats the plain rubric score.

### 4.8 Confidence and review

Confidence combines agreement between gradings (50%), share of verified quotes (30%) and grading
method (20%); a single grading is capped at 0.75 and a suspected manipulation at 0.5. Answers are
flagged for review on manipulation, disagreement, unsupported evidence, copying, invalid input or
offline grading.

### 4.9 Honest failure

If no LLM is configured or every provider fails, the API returns HTTP 503 with *"AI evaluation is
unavailable … No score was produced."*; no attempt is stored. An offline keyword estimate exists
for demonstrations but is disabled by default, and when enabled it is labelled "Offline estimate —
not graded by AI" in the interface and always sent to teacher review.

## 5. Features

**Students:** sign-up; assignments and practice; instant results with score ring, verdict,
rubric breakdown with the calculation, key-point checklist, highlighted evidence, strengths,
weaknesses, improvements and a model answer; history; progress by topic, trend and verdicts;
PDF report.

**Teachers:** class overview; question bank with AI-drafted answer keys, key points, marking
notes and custom weights; assignments with due dates, re-submission and model-answer visibility
settings; submissions grid; review queue with overrides that require a reason; a grader
playground; exams graded from ZIPs of scanned or handwritten sheets; gradebook and report cards.

**Admins:** user management.

## 6. Data model (main tables)

| Table | Key fields |
|---|---|
| `users` | username, password hash, role, active |
| `questions` | text, topic, difficulty, max marks, reference answer, key points, weights, notes, practice, archived |
| `assignments` / `assignment_questions` | title, due date, re-submission, reveal model answer, published; ordered questions |
| `attempts` | student, question, assignment, answer, answer hash, attempt number, evaluation |
| `evaluations` | scores and breakdown (JSON), verdict, feedback, integrity, review status, teacher score |
| `jobs` | kind, status, progress, result |

The answer hash makes duplicate submissions idempotent: resubmitting the same text returns the
earlier result instead of grading (and billing) it again.

## 7. User-interface design

Three visual directions were weighed:

1. **Midnight Ink** — dark-first, deep navy surfaces, violet brand colour with a cyan accent,
   soft glows; the look of modern developer tools and AI products.
2. **Exam Paper** — light, editorial, serif headings, red-pen accents; familiar but dated, and
   weak for dense dashboards.
3. **Campus Playful** — bright colours, illustrations and gamified badges; friendly, but less
   credible for an evaluation tool and for a recruiter-facing portfolio.

**Midnight Ink** was chosen because it reads as a professional AI product, suits long reading and
data-dense views, and matches what students see in industry tools. It ships with a full **light
theme** (toggle, remembered per device, follows the system setting by default). All colours are
design tokens with WCAG AA contrast in both themes; layouts are responsive down to 375 px with a
mobile navigation drawer; components have visible focus rings, ARIA roles and labels, a skip
link, and honour reduced-motion preferences. Charts (score ring, meters, trend, verdict mix) are
hand-written SVG, avoiding a chart-library dependency.

## 8. Security

* Bearer-token authentication, roles enforced on every endpoint, password rules, sign-in lockout,
  token revocation on password change.
* Students only ever see their own attempts; answer keys are never sent to students; the model
  answer is withheld when an assignment hides it (including from the PDF and generic endpoints).
* Prompt-injection defences (escaping, data-only instruction, pattern scan, LLM flag).
* Rate limits on sign-up and per-student evaluations; input length limits.
* Secrets only in `.env` (documented in `.env.example`); ZIP uploads handled defensively.
* Deployment hardening: nginx with a strict Content Security Policy, security headers and gzip;
  API port bound to localhost; Compose refuses to start without a database password; optional
  Caddy front door with automatic HTTPS and HSTS; an admin **deployment self-check** that flags
  demo passwords, disabled sign-in, a missing LLM key and similar problems (see `docs/DEPLOYMENT.md`).

## 9. Testing and verification

| Check | Result |
|---|---|
| Automated tests (pytest; offline with fake embeddings and a scripted LLM) | **270 passed** |
| Lint (ruff) | passes |
| Frontend strict TypeScript check and production build | passes |
| End-to-end walkthrough in a browser (scratch database) | passes; see below |

The tests cover the rubric arithmetic, verdict rules and caps, screening (empty, too short, too
long, gibberish, off-topic, copied), consensus merging, evidence verification, prompt
construction and escaping, provider failover and malformed-output retries, the question-bank and
assignment APIs, duplicate and re-submission rules, due dates, model-answer hiding, copy
detection between students, teacher overrides, rate limits, unauthorised access, and the "no AI ⇒
no score stored" rule.

**Sample cases** (`data/sample_cases.json`): one question with ten answers — strong, partial,
incorrect, irrelevant, generic, keyword stuffing, copied from the reference, gibberish, empty and
too short — each with the expected verdict and score range. The offline test feeds scripted
criterion scores (what a careful grader would give) through the real scoring code and checks every
verdict and range; `experiments/sample_cases.py` runs the same cases against a live LLM.

**Browser walkthrough:** student sign-up; practice answer → grading progress → result page;
duplicate submission returns the earlier result; a student is redirected away from teacher pages
and gets 403 from teacher APIs; teacher overview; review queue override (with validation of
out-of-range marks and a required reason) reaching the student; assignment creation, publishing
and the submissions grid; dark and light themes; 375 px mobile layout; the 503 message when no
LLM is configured.

## 10. Limitations

* **No live-LLM accuracy figures yet.** The development machine had no LLM API key, so grading
  quality against human scores has only been measured for the keyword baseline (MAE 1.57 on a
  0–10 scale, Pearson 0.79, QWK 0.51 on 15 records; leave-one-out MAE 1.14 after calibration).
  Run `python -m experiments.benchmark` and `python -m experiments.sample_cases` with a key to
  measure the LLM grader.
* Thresholds for off-topic and copy detection were tuned on a small set of questions.
* Three gradings per answer triple the LLM cost; `GRADING_SAMPLES=1` trades reliability for cost.
* The LLM may still be wrong on niche topics without a reference answer; the review queue is the
  safeguard.
* Text answers only in the web app (spoken answers are future work).

## 11. Future scope

1. **Live benchmark** on a public short-answer dataset (e.g. Mohler) and on teacher-graded
   placement answers, reporting MAE and QWK per verdict.
2. **Mock-interview mode** — spoken answers transcribed by speech-to-text, graded on the same
   rubric plus fluency.
3. **Adaptive practice** — recommend questions from the weakest topics and criteria.
4. **Company-specific question packs** and difficulty calibration from student performance.
5. **LMS integration** (Google Classroom, Moodle) and single sign-on.

## 12. Viva quick reference

* **Why not just ask the LLM for a score?** Single prompts drift between runs, over-reward length,
  can be manipulated and give unverifiable reasons. We fix each: fixed rubric, rule-based verdicts
  and caps, three gradings with medians, escaped input, verified quotes.
* **Why weights 30/20/15/10/10/10/5?** Interviewers care most about whether the answer is right
  and complete; depth separates good from adequate; presentation matters but cannot rescue a wrong
  answer. Teachers can change them.
* **Why are embeddings not part of the score?** On-topic answers have high cosine similarity
  whether right or wrong, so similarity inflated wrong answers. Embeddings are used only where they
  are reliable: detecting off-topic answers.
* **What happens without an API key?** The API returns 503 and stores nothing. The UI says AI
  grading is unavailable; no number is shown.
* **How is copying detected?** Shared 3-word phrases with the model answer, or with classmates
  after removing phrases from the model answer, so two students both quoting the textbook are not
  flagged.
* **How do teachers stay in control?** Every grade can be overridden with a reason; flagged
  answers wait in a queue; reviewed answers guide future grading.
