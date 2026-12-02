# 🎓 ExplainGrade-AI
### AI answer evaluation for placement preparation

![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green)
![React](https://img.shields.io/badge/React-19-61dafb)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 📌 Overview

ExplainGrade-AI helps students prepare for technical and HR placement interviews. A teacher sets
a question; a student writes an answer; the AI grades it like a strict examiner and explains the
grade: a score you can trace criterion by criterion, a verdict, the key points that were covered
or missed, strengths, weaknesses, how to improve, and a model answer.

The core goal is **accurate, fair evaluation**: long, confident or keyword-stuffed answers do
not earn marks; wrong, off-topic and copied answers are caught; and when the AI cannot grade, the
system says so instead of inventing a score.

| Component | Technology |
|-----------|-----------|
| Scoring | Fixed 7-criterion placement rubric, weighted, with verdict caps |
| LLM grading | Gemini, OpenAI or Claude, schema-enforced structured output, 3 independent gradings |
| Screening | Empty / too short / gibberish / off-topic / copied-from-reference / copied-from-classmate |
| Evidence | Every high score must quote the answer; quotes are verified against the text |
| Teacher in the loop | Review queue, overrides with a reason, reviewed answers become grading examples |
| Question bank | Topics (OS, DBMS, OOP, DSA, CN, System Design, HR…), difficulty, key points, AI-drafted answer keys |
| Assignments | Publish question sets with due dates, re-submission rules and model-answer visibility |
| Practice & progress | Self-practice, per-topic averages, score trend, verdict mix |
| Web app | React 19 + TypeScript + Vite + Tailwind CSS v4, dark and light themes, responsive, accessible |
| Embeddings / RAG | `all-MiniLM-L6-v2`, FAISS per-course reference collections |
| Exams | Whole answer sheets (typed, scanned, handwritten via vision LLM), gradebook, report cards |
| Reliability | Calibration on human grades, benchmark harness (MAE, Pearson, QWK) |
| Storage | SQLite or PostgreSQL via SQLAlchemy, Alembic migrations |
| Security | Bearer-token sign-in, student / teacher / admin roles, rate limits, injection defences |
| Delivery | Docker Compose (Postgres, API, worker, nginx web, optional Caddy HTTPS), deployment self-check, GitHub Actions CI |

---

## 🧭 The two workspaces

**Students** (`/app`) sign up themselves, then:
* answer **assignments** published by teachers, or any **practice** question, as often as they like;
* write answers that are **saved as they type** (a refresh or a failed request loses nothing);
* see the result immediately: score ring, verdict, rubric breakdown with the arithmetic shown,
  key-point checklist, strengths / weaknesses / improvements, the passages the grader quoted
  highlighted in their answer, and the model answer behind a "Reveal" button;
* track **progress**: per-topic averages (weakest first), recent trend, verdict mix.

**Teachers** (`/teach`) get:
* an **overview** of the class: averages, topic performance, verdict mix, latest answers, and a
  warning if no LLM key is configured;
* a **question bank** with an editor: reference answer, key points, marking notes, custom rubric
  weights, practice toggle, and **Draft with AI** for the answer key (always reviewed before saving);
* **assignments**: pick questions, set a due date, allow or block re-submission, show or hide the
  model answer, publish; then a **submissions grid** (students × questions) with CSV export;
* the **review queue** and per-answer review: approve the AI score, or override it with marks and a
  required reason that the student sees;
* **Try the grader**: grade any answer against any answer key (with sample answers to load);
* **Exams & sheets**: grade a whole class from a ZIP of answer sheets, see class insights (averages,
  weakest criteria, most-missed concepts, copy check), download the gradebook and report cards;
* **Reference docs**: upload course notes and textbook chapters (PDF, text, scans) that the grader
  consults, and test which passages it would retrieve.

**Admins** also manage users on the **Account** page (add, change role, deactivate, reset a
forgotten password) and see a **deployment check** on the overview:
demo passwords, disabled sign-in, a missing LLM key and other problems, each with its fix.

---

## 🧠 How an answer is evaluated

### The rubric

Every answer is scored 0–10 on seven criteria. Teachers may change the weights per question
(they are rescaled to add up to 100%).

| Criterion | Weight | What it measures |
|---|---|---|
| Correctness | 30% | Are the technical claims right? |
| Completeness | 20% | Are the expected key points covered? |
| Technical depth | 15% | Does it explain *why/how*, not just name things? |
| Relevance | 10% | Does it answer the question that was asked? |
| Clarity | 10% | Is it well organised and easy to follow? |
| Examples | 10% | Concrete examples, use cases or code where they help |
| Originality | 5% | Own words rather than copied or generic text |

```
total  = Σ (weight × criterion score) ÷ Σ weights        (0–10)
marks  = total ÷ 10 × the question's maximum marks
```

### Verdicts and caps

The verdict is decided by rules on the criterion scores (the LLM's own verdict is one input), and
some verdicts cap the total so that length or style cannot rescue a wrong answer:

| Verdict | When | Cap |
|---|---|---|
| Not a valid answer | Empty, too short, gibberish | 0 |
| Irrelevant | Off-topic (embedding check) or relevance ≤ 2 | 1.0 / 10 |
| Incorrect | Correctness ≤ 3 | 3.0 / 10 |
| Generic / vague | Little concrete content (low depth, examples and completeness) | 4.0 / 10 |
| Copied | Mostly copied from the model answer or a classmate | originality = 0, flagged |
| Correct | Total ≥ 8, correctness ≥ 8, completeness ≥ 7 | — |
| Incomplete | What is written is right (correctness ≥ 6) but key points are missing | — |
| Partially correct | Everything else | — |

### The pipeline

Every evaluation runs a 10-step agent pipeline; the trace (status and timing per step) is stored
with the result and shown to teachers.

1. **Integrity Guard**: scans the answer for text aimed at the grader ("ignore the rubric",
   "give me full marks", forged JSON, fake prompt tags).
2. **Embedding**: question↔answer and reference↔answer cosine similarity.
3. **Screening**: rejects empty / too-short / too-long input; scores gibberish 0; marks clearly
   off-topic answers irrelevant **without calling the LLM** (cosine < `OFFTOPIC_HARD_THRESHOLD`)
   and warns the grader about borderline ones; detects copying from the model answer (3-word
   phrase containment) and from other students' answers (phrases not in the model answer).
4. **Retriever**: relevant passages from the course's reference documents (query = question +
   model answer, never the student answer).
5. **Teacher Examples**: answers to the same question a teacher already reviewed, so the grader
   matches that teacher's standard.
6. **Concept Extraction**: concept coverage against the model answer and key points.
7. **Rubric Evaluation**: the LLM scores each criterion with a reason and a verbatim quote, and
   marks each key point covered / partial / missing — `GRADING_SAMPLES` times in parallel; each
   criterion takes the median, the verdict a majority vote.
8. **Evidence Verification**: checks that every quote is really in the answer. Correctness,
   completeness, depth and examples need a verified quote to keep a high score.
9. **Feedback**: rubric breakdown, verdict and cap, confidence, review flags, feedback.
10. **Report**: assembles and stores the result.

If a critical step fails, the API returns an error. **It never makes up a score.** Without an
LLM key, evaluation requests return `503` with *"No score was produced."* An optional offline
keyword estimate exists (`ALLOW_RULE_BASED_FALLBACK=true`), but it is off by default, is labelled
"Offline estimate — not graded by AI" everywhere, and always goes to teacher review.

### No model answer?

The reference answer is optional. Without one, the grader uses its own expertise, derives 3–6
key points itself, and writes a model answer that is shown to the student. Teachers are told this
is less consistent and encouraged to add an answer key (or have the AI draft one to edit).

### LLM providers

* Providers with a key in `.env` are tried in `LLM_PROVIDER_ORDER`. If one fails (bad key,
  quota, outage), the next one is used. Every attempt is listed in `llm.attempts`.
* An API key sent with a request is used only with its own provider. The provider is detected
  from the key prefix, or you can pass `provider`.
* All providers must return the same JSON schema, which is validated before use. A malformed
  reply is retried once.

### Reliability: how much can you trust a grade?

* **Several independent gradings.** Each answer is graded `GRADING_SAMPLES` times (default 3)
  in parallel. Criteria take per-criterion medians, and the spread between gradings is a
  measured agreement signal. `SECOND_OPINION_PROVIDER` adds one grading from a different vendor.
* **Evidence verification.** Quotes are matched against the answer, ignoring case, spacing,
  quote style and small typos. Verified quotes are highlighted in the UI. Invented quotes earn
  nothing.
* **Confidence from evidence, not guesswork.** Confidence combines grading agreement (50%),
  share of verified quotes (30%) and grading method (20%). A single grading is capped at 75%, a
  suspected manipulation attempt at 50%. The breakdown is in `scores.confidence_factors`.
* **Teacher review queue.** Answers are flagged on: possible manipulation, gradings more than
  `REVIEW_SPREAD_THRESHOLD` apart, unsupported evidence, copying, invalid input, or offline
  grading. Teachers approve the AI score or override it with a reason.
* **Learning from teachers.** Reviewed answers become graded examples in the prompt for later
  answers to the same question (`FEW_SHOT_EXAMPLES`), and training data for calibration.

### Calibration

With human-graded answers, from a benchmark or from teacher reviews, the system can fit

```
final = a × (10 × cosine) + b × rubric_score + c        (ridge regression)
```

A calibration is saved only if leave-one-out cross-validation shows it beats the plain rubric
score, and is applied only after `CALIBRATION_MIN_SAMPLES` examples. Verdict caps are applied
after calibration. Each result reports whether calibration was applied.

### Grading integrity

The student answer is untrusted input. It is placed inside `<student_answer>` tags, and any
prompt-section tags inside it are escaped so it cannot break out. The system prompt tells the
model to treat it as data and to report manipulation attempts. Either signal (pattern scan or
LLM) flags the evaluation for teacher review and caps its confidence at 50%.

### Exams and answer sheets

1. **Create an exam** (Exams page or `POST /api/exams`): numbered questions, each with its own
   model answer, marks and optional rubric.
2. **Grade answer sheets**: upload a ZIP with one file per student (scans, photos or `.txt`),
   named `R01_Asha_Rao.pdf` (roll number, then name). Each sheet is split on its labels (`Q1`,
   `Q.2)`, `Ans 3`, `Question No. 4`) and each answer is graded against **its own** question.
   Unanswered questions score 0. Labels that match no question are reported.
3. **Handwriting**: with `OCR_ENGINE=auto` and an API key, pages go to a vision model that is
   told to transcribe exactly, without fixing spelling, grammar or facts. Without a key,
   Tesseract is used (printed text only), with a warning.
4. **Outputs**: gradebook (CSV), a PDF report card per student (or all in one ZIP), class
   analytics and a copy check (pairs sharing many phrases that are *not* in the model answer).

Marks always use the teacher's score where an answer has been reviewed.

### Accounts and roles

Sign-in is **on by default** (`AUTH_ENABLED=true`).

| Role | Can |
|---|---|
| student | Sign up, answer assignments and practice questions, see **only their own** results |
| teacher | Question bank, assignments, submissions, review, exams, analytics, documents, jobs |
| admin | Teacher rights plus user management |

* **First start**: if there are no users, an `admin` account is created. Set `ADMIN_PASSWORD`, or
  a random password is written to `data/initial_admin_password.txt`. Sign in, change it on the
  **Account** page, then delete the file.
* Students create their own accounts (`ALLOW_STUDENT_SIGNUP`, limited to 10 per IP per hour);
  teachers are created by an admin.
* Students may request `STUDENT_EVALUATIONS_PER_HOUR` evaluations per hour (default 60).
* Five failed sign-ins for the same username and client lock that pair out for five minutes.
  Changing a password signs out every other session.
* Command line: `python -m scripts.manage list-users | create-user NAME --role teacher |
  set-password NAME | deactivate NAME | seed-questions`.

### Background jobs

Whole-class grading runs as a **job**: the API queues it and returns immediately, a worker runs
it, and the UI shows live progress with a Cancel button. The queue is a database table (no extra
service). By default the API runs one worker thread itself; in Docker Compose a separate
`worker` service runs `python -m app.worker`. ZIP uploads are treated as untrusted (no archive
paths on disk; file count, size and compression ratio are limited).

---

## 📁 Project Structure

```
ExplainGrade-AI/
├── app/
│   ├── main.py             # FastAPI app: evaluation, review, analytics, RAG endpoints
│   ├── routers/            # assessments.py (questions, assignments, attempts, practice,
│   │                       #   progress), auth.py, exams.py, jobs.py
│   ├── evaluator.py        # Entry point: evaluate_answer / evaluate_batch
│   ├── rubric.py           # The 7 criteria, weights, verdict rules and caps, score breakdown
│   ├── answer_checks.py    # Length, gibberish and copy screening
│   ├── assessments.py      # Question bank, assignments, attempts, progress (service layer)
│   ├── agents/             # 10-step pipeline (integrity → screening → … → report)
│   ├── llm/                # Providers, prompts, schema, consensus, router, offline estimate
│   ├── evidence.py         # Verifies quoted evidence against the answer
│   ├── scoring.py          # Rubric score, calibration, confidence, verdict caps
│   ├── feedback.py         # Student-facing feedback
│   ├── integrity.py        # Manipulation scan + review flags
│   ├── ratelimit.py        # Per-student evaluation quota
│   ├── rubric_generator.py # AI-drafted answer keys and exam rubrics
│   ├── exams.py            # Answer-sheet grading, gradebook, analytics, copy check
│   ├── jobs.py, worker.py  # Background job queue and worker
│   └── report_generator.py # PDF reports and report cards
├── web/                    # React + TypeScript + Vite + Tailwind web app
│   ├── src/components/     # ui/ (design system), layout/, evaluation/ (result view, review…)
│   ├── src/pages/          # public/, student/, teacher/, shared/
│   ├── src/lib/            # API client, auth, types, formatting, theme
│   ├── Dockerfile, nginx.conf
├── database/               # Models, repositories, session (runs migrations at start-up)
├── migrations/             # Alembic migrations (alembic.ini at the root)
├── rag/, ocr/              # Reference documents (FAISS); OCR and Q1/Q2 splitting
├── frontend/               # Legacy Streamlit UI (still works)
├── scripts/manage.py       # Accounts and question-bank seeding
├── experiments/            # benchmark.py, calibrate.py, sample_cases.py, metrics, plots
├── tests/                  # pytest suite (offline: fake embeddings, scripted LLM)
├── data/question_bank.json # 16 placement questions with answer keys (seed data)
├── data/sample_cases.json  # Strong / partial / wrong / irrelevant / generic / … test answers
├── data/dataset.json       # 15 Q&A records with reference scores (benchmark smoke test)
├── docs/PROJECT_REPORT.md  # Academic write-up (problem, design, AI approach, evaluation)
├── docs/DEPLOYMENT.md     # Server deployment: Docker, HTTPS, backups, security checklist
├── deploy/Caddyfile       # Optional HTTPS front door (compose profile `https`)
└── config.py               # All settings, read from .env
```

---

## ⚙️ Setup

You need **Python 3.12** (3.9+ works) and **Node.js 20+** (for the web app).

```bash
python3.12 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then add an LLM API key (see below)
```

```bash
cd web && npm install && cd ..
```

PDFs need Poppler; Tesseract is only needed to OCR scans **without** an LLM key:
`brew install poppler tesseract` (macOS). NLTK data downloads automatically on first run.

### What you must provide

* **An LLM API key** — required for grading. Put **one** of these in `.env` (never in code):
  `GEMINI_API_KEY` (a free key from Google AI Studio works), `OPENAI_API_KEY` or
  `ANTHROPIC_API_KEY`. Without a key the app runs, but every evaluation returns a clear
  "AI evaluation is unavailable … No score was produced" error.
* **An admin password** — set `ADMIN_PASSWORD` in `.env`, or use the generated one in
  `data/initial_admin_password.txt` after the first start.
* For Docker: `POSTGRES_PASSWORD`.

### Configuration

Everything is configured in `.env` (see `.env.example` for every option). The most important:

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | empty | LLM credentials (one is required) |
| `LLM_PROVIDER_ORDER` | `gemini,openai,anthropic` | Provider priority |
| `GEMINI_MODEL` / `OPENAI_MODEL` / `ANTHROPIC_MODEL` | `gemini-2.5-flash` / `gpt-4o-mini` / `claude-opus-5-5` | Models |
| `GRADING_SAMPLES` | `3` | Independent gradings per answer (each is one LLM call) |
| `ALLOW_RULE_BASED_FALLBACK` | `false` | Offline keyword estimate when no LLM works |
| `SIMILARITY_WEIGHT` / `LLM_WEIGHT` | `0.0` / `1.0` | Blend raw similarity into the score (off: it inflates wrong answers) |
| `MIN_ANSWER_WORDS` / `MAX_ANSWER_CHARS` | `3` / `8000` | Answer length limits |
| `OFFTOPIC_HARD_THRESHOLD` / `OFFTOPIC_SOFT_THRESHOLD` | `0.12` / `0.25` | Off-topic screening (question↔answer cosine) |
| `COPY_REFERENCE_THRESHOLD` | `0.75` | Phrase overlap with the model answer that counts as copied |
| `STUDENT_EVALUATIONS_PER_HOUR` | `60` | Per-student evaluation quota |
| `ALLOW_STUDENT_SIGNUP` | `true` | Students can create their own accounts |
| `REVIEW_SPREAD_THRESHOLD` | `2.0` | Grading disagreement that triggers review |
| `FEW_SHOT_EXAMPLES` | `3` | Teacher-reviewed examples given to the grader |
| `AUTH_ENABLED` | `true` | Require sign-in (false = everyone is admin; local only) |
| `ADMIN_PASSWORD` | empty | First admin's password (empty: generated into `data/`) |
| `DATABASE_URL` | SQLite file | `postgresql+psycopg://…` for PostgreSQL |
| `OCR_ENGINE` | `auto` | `auto` / `vision` / `tesseract` for scanned answer sheets |

---

## 🚀 Running

**1. API** (applies database migrations automatically):

```bash
uvicorn app.main:app --reload --port 8000
```

**2. Load the placement question bank** (once; safe to re-run):

```bash
python scripts/manage.py seed-questions
```

**3. Web app** (in a second terminal; proxies API calls to `:8000`):

```bash
cd web && npm run dev
```

Open **http://localhost:5173**. Sign in as `admin` for the teacher workspace, or click
**Start practising** to create a student account. API docs: http://localhost:8000/docs.

The legacy Streamlit UI still works: `streamlit run frontend/app.py` (port 8501).

### Production build of the web app

```bash
cd web && npm run build      # type-checks, then writes web/dist/
```

### Docker (PostgreSQL, API, worker, web)

```bash
cp .env.example .env        # set ADMIN_PASSWORD, POSTGRES_PASSWORD and an LLM key
docker compose up -d --build
docker compose exec api python scripts/manage.py seed-questions
```

Web app: **http://localhost:8080** (nginx serves the React build and proxies the API, so
`/docs` works there too). The API's own port is bound to `127.0.0.1:8000`. Compose refuses to
start without `POSTGRES_PASSWORD`. Profiles: `--profile https` adds Caddy with automatic
Let's Encrypt certificates (set `DOMAIN`), `--profile legacy` adds the Streamlit UI on :8501.

**Putting it on a server:** follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) (requirements, HTTPS,
backups, updates, security checklist).

### Database migrations

Schema changes are Alembic migrations in `migrations/versions/`, applied at start-up. To change
the schema, edit `database/models.py`, then `alembic revision --autogenerate -m "…"`. A test
fails if models and migrations drift apart.

### Tests and checks

```bash
pytest -q                     # 270 tests, offline (fake embeddings, scripted LLM)
ruff check .                  # lint
cd web && npm run build       # strict TypeScript check + production build
```

To run the tests against PostgreSQL, set `TEST_DATABASE_URL=postgresql+psycopg://…`. CI runs
lint, the tests on SQLite and PostgreSQL 16, the web build, and Docker builds with a smoke test.

### Checking grading quality with a real key

```bash
python -m experiments.sample_cases          # strong / partial / wrong / irrelevant / … answers
python -m experiments.benchmark data/dataset.json   # MAE, Pearson, QWK vs. human scores
```

`sample_cases` grades the cases in `data/sample_cases.json` with the live LLM and reports
whether each verdict and score lands in its expected range. The offline test suite checks the
same cases with scripted grader output.

---

## 📡 API Endpoints

Interactive documentation with request/response schemas: `/docs`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Status, auth mode, configured LLM providers |
| GET | `/api/rubric` | Criteria, default weights, verdicts and caps |
| POST | `/api/auth/login`, `/api/auth/register` | Sign in / student sign-up → bearer token |
| GET | `/api/auth/me` | Current user |
| POST | `/api/auth/change-password` | Change your password |
| GET/POST/PATCH | `/api/auth/users` | Manage users (admin) |
| GET | `/api/topics` | Placement topics |
| GET/POST | `/api/questions` | Question bank (teacher) |
| GET/PATCH/DELETE | `/api/questions/{id}` | One question; DELETE archives it |
| POST | `/api/questions/draft-reference` | AI-draft a model answer and key points |
| GET/POST | `/api/assignments` | Assignments (teacher) |
| GET/PATCH/DELETE | `/api/assignments/{id}` | One assignment; PATCH `published` to publish |
| GET | `/api/assignments/{id}/submissions`, `/gradebook.csv` | Students × questions grid; CSV export |
| GET | `/api/teacher/overview` | Class statistics |
| GET | `/api/student/assignments`, `/api/student/assignments/{id}` | A student's published assignments |
| POST | `/api/student/assignments/{a}/questions/{q}/attempts` | Submit an answer (graded at once) |
| GET | `/api/practice/questions` | Practice questions (no answer keys) |
| POST | `/api/practice/questions/{id}/attempts` | Submit a practice answer |
| GET | `/api/attempts`, `/api/attempts/{id}` | Attempts (students: own only, sanitised) |
| GET | `/api/student/progress` | Per-topic averages, trend, verdicts |
| POST | `/evaluate` (`/evaluate/text`) | Evaluate any answer against any answer key |
| GET | `/api/review/queue` | Flagged evaluations waiting for a teacher |
| POST | `/api/evaluations/{id}/review` | Approve, or override with `teacher_marks` and a reason |
| GET | `/api/evaluations/{id}`, `/api/evaluations/{id}/report.pdf` | One evaluation / PDF |
| POST | `/api/exams`; GET `/api/exams`, `/api/exams/{id}` | Exams |
| POST | `/api/exams/{id}/jobs/sheets-zip` | Grade a ZIP of answer sheets in the background |
| GET | `/api/exams/{id}/submissions`, `/gradebook.csv`, `/report-cards.zip`, `/analytics`, `/copy-check` | Exam results |
| GET | `/api/jobs`, `/api/jobs/{id}`; POST `/api/jobs/{id}/cancel` | Background jobs |
| POST | `/teacher-documents/upload?collection=…` | Index a reference document |
| GET/POST/DELETE | `/rag/collections`, `/rag/retrieve`, `/rag/reset` | Reference collections |
| GET | `/api/calibration`; POST `/api/calibration/fit` | Score calibration |
| GET | `/api/admin/security-check` | Deployment self-check (admin) |

### Example

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "…"}' | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

curl -X POST http://localhost:8000/evaluate \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "question": "What is a deadlock? Explain the four necessary conditions.",
    "model_answer": "Processes blocked forever, each holding a resource and waiting for another…",
    "key_points": ["Mutual exclusion", "Hold and wait", "No preemption", "Circular wait"],
    "topic": "Operating Systems", "difficulty": "medium", "max_marks": 10,
    "student_answer": "A deadlock is when two processes wait for each other forever…"
  }'
```

Key fields of the response (values are illustrative):

```json
{
  "verdict": "partially_correct", "marks": 4.6,
  "scores": {
    "final_score": 4.6, "grade": "F", "confidence_score": 0.81, "evaluation_method": "gemini",
    "breakdown": {
      "criteria": [{"key": "correctness", "label": "Correctness", "weight": 30, "score": 7, "contribution": 2.1}],
      "formula": "total = Σ (weight × criterion score) ÷ Σ weights; …",
      "raw_total": 4.6, "cap": {"applied": false, "limit": null, "reason": ""},
      "total": 4.6, "marks": 4.6, "percentage": 46.0, "verdict": "partially_correct",
      "verdict_reason": "Shows partial understanding: some key points are covered, others are missing or weak."
    },
    "key_points": [{"point": "Circular wait", "status": "covered", "evidence": "wait for each other"}],
    "criteria_scores": [{"key": "correctness", "score": 7, "evidence": "…", "reason": "…", "evidence_status": "verified"}]
  },
  "feedback": {"summary": "…", "strengths": ["…"], "weaknesses": ["…"], "improvement_tips": ["…"],
               "missing_points": ["Hold and wait", "No preemption"], "model_answer": "…"},
  "integrity": {"needs_review": false, "flags": [], "review_reasons": []},
  "llm": {"provider": "gemini", "consensus": {"samples": 3, "scores": [4.4, 4.6, 4.9], "spread": 0.5}},
  "warnings": [], "evaluation_id": "…"
}
```

---

## 🧮 Grades

| Score (0–10) | Grade |
|-------|-------|
| 9–10  | A+ |
| 8–9   | A  |
| 7–8   | B  |
| 6–7   | C  |
| 5–6   | D  |
| < 5   | F  |

---

## 🗺️ Roadmap

* **Phases 1–4 (done):** provider layer and structured output, evidence-checked scoring,
  multi-sample confidence, review queue, calibration and benchmarks, exams with OCR, sign-in and
  roles, PostgreSQL, job queue, Docker, CI.
* **Phase 5 (done):** placement-prep focus: 7-criterion rubric with verdicts and caps, answer
  screening, question bank, assignments, practice, progress, student sign-up, rate limits, and
  the React web app.
* **Next ideas:** live-LLM accuracy numbers on a public dataset, mock-interview mode with spoken
  answers, adaptive practice from weak topics, LMS integration.

---

## 📄 License

MIT License, free to use for academic and research purposes.
