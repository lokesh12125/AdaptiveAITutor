"""
app/exams.py
------------
Exams: create them, grade whole answer sheets, and analyse a class.

* An exam has numbered questions, each with its own model answer, rubric and
  marks. A student's answer sheet is split on its question labels (Q1, Ans 2,
  Question 3 …) and every answer is graded against *its own* answer key.
* Marks use the teacher's score when an answer has been reviewed, so totals,
  gradebooks and report cards always reflect the latest decision.
* Class analytics: per-question and per-criterion mastery for every student,
  weakest rubric criteria, most-missed concepts.
* Copy check: pairs of students whose answers to the same question share
  unusually many phrases that are not from the model answer.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from itertools import combinations
from typing import Optional

logger = logging.getLogger("ExplainGrade.exams")

MIN_ANSWER_CHARS = 5
GRADING_WORKERS = 3


class ExamError(ValueError):
    """Invalid exam data or an answer sheet that cannot be graded."""


# ─────────────────────────────────────────────
# Exams
# ─────────────────────────────────────────────

def create_exam(title: str, questions: list, subject=None, description=None, collection=None) -> dict:
    from database.exam_repository import ExamRepository
    from rag.vector_store import InvalidCollectionError, normalize_collection_name

    if not title or not title.strip():
        raise ExamError("An exam needs a title.")
    if not questions:
        raise ExamError("An exam needs at least one question.")
    numbers = [int(q["number"]) for q in questions]
    if len(set(numbers)) != len(numbers):
        raise ExamError("Question numbers must be unique.")
    for q in questions:
        if int(q["number"]) < 1:
            raise ExamError("Question numbers start at 1.")
        if not str(q.get("question", "")).strip() or not str(q.get("model_answer", "")).strip():
            raise ExamError(f"Q{q['number']} needs both a question and a model answer.")
    if collection:
        try:
            collection = normalize_collection_name(collection)
        except InvalidCollectionError as exc:
            raise ExamError(str(exc)) from exc

    exam = ExamRepository.create_exam(
        title.strip(), sorted(questions, key=lambda q: int(q["number"])),
        subject=subject, description=description, collection=collection,
    )
    return exam.to_dict()


def get_exam_or_error(exam_id: str):
    from database.exam_repository import ExamRepository

    exam = ExamRepository.get_exam(exam_id)
    if exam is None:
        raise LookupError("Exam not found.")
    return exam


# ─────────────────────────────────────────────
# Grading answer sheets
# ─────────────────────────────────────────────

def map_answers_to_questions(exam, text: str = "", pages: Optional[list] = None,
                             answers: Optional[dict] = None) -> tuple:
    """
    Returns ({question_number: answer_text}, unmatched_segments).

    `answers` (explicit per-question text) wins; otherwise the sheet text is
    split on its question labels. A sheet without labels is accepted only for
    single-question exams.
    """
    from ocr import split_pages_into_questions, split_text_into_questions

    numbers = {q.number for q in exam.questions}
    if answers:
        mapped, unmatched = {}, []
        for key, value in answers.items():
            number = int(re.sub(r"\D", "", str(key)) or 0)
            (mapped.__setitem__(number, str(value)) if number in numbers
             else unmatched.append({"label": str(key), "answer": str(value)}))
        return mapped, unmatched

    segments = split_pages_into_questions(pages) if pages else split_text_into_questions(text or "")
    if not segments:
        if len(numbers) == 1 and (text or "").strip():
            return {next(iter(numbers)): text.strip()}, []
        raise ExamError(
            "Could not find question labels (Q1, Q2, Ans 3 …) in the answer sheet, so the answers "
            "cannot be matched to questions. Add labels or enter each answer separately."
        )

    mapped, unmatched = {}, []
    for segment in segments:
        number = int(segment.question_id[1:])
        if number in numbers:
            mapped[number] = f"{mapped[number]}\n{segment.answer}".strip() if number in mapped else segment.answer
        else:
            unmatched.append({"label": segment.question_id, "answer": segment.answer})
    return mapped, unmatched


def grade_submission(
    exam_id: str,
    student_name: str,
    roll_number: Optional[str] = None,
    text: str = "",
    pages: Optional[list] = None,
    answers: Optional[dict] = None,
    source: str = "text",
    filename: Optional[str] = None,
    ocr: Optional[dict] = None,
    api_key: Optional[str] = None,
    provider: Optional[str] = None,
) -> dict:
    """Grade every answer on one student's sheet against its own question."""
    from app.agents.pipeline import persist_evaluation
    from app.evaluator import evaluate_answer
    from database.exam_repository import ExamRepository

    if not student_name or not student_name.strip():
        raise ExamError("Enter the student's name.")
    exam = get_exam_or_error(exam_id)
    mapped, unmatched = map_answers_to_questions(exam, text=text, pages=pages, answers=answers)
    to_grade = [q for q in exam.questions if len((mapped.get(q.number) or "").strip()) >= MIN_ANSWER_CHARS]
    if not to_grade:
        raise ExamError("None of the exam's questions has an answer on this sheet.")

    def grade(question):
        return question, evaluate_answer(
            question=question.question,
            model_answer=question.model_answer,
            student_answer=mapped[question.number].strip(),
            rubric=question.rubric,
            collection=exam.collection,
            api_key=api_key,
            provider=provider,
            persist=False,
        )

    with ThreadPoolExecutor(max_workers=min(GRADING_WORKERS, len(to_grade))) as pool:
        outcomes = list(pool.map(grade, to_grade))

    for question, result in outcomes:
        if "error" in result:
            raise ExamError(f"{question.label}: {result['error']}") if result.get("error_type") == "validation" \
                else RuntimeError(f"{question.label}: {result['error']}")

    student = ExamRepository.get_or_create_student(student_name, roll_number)
    raw_text = text or "\n\n".join(f"Q{n}\n{a}" for n, a in sorted(mapped.items()))
    submission_id = ExamRepository.create_submission(
        exam_id=exam.id, student_id=student.id, source=source, filename=filename,
        ocr_json=ocr, raw_text=raw_text, unmatched_json=unmatched or None,
    )
    for question, result in outcomes:
        persist_evaluation(result, submission_id=submission_id, exam_question_id=question.id)

    return submission_detail(submission_id)


# ─────────────────────────────────────────────
# Reading results
# ─────────────────────────────────────────────

def effective_score(evaluation) -> Optional[float]:
    """0-10 score: the teacher's when reviewed, otherwise the AI's."""
    if evaluation is None:
        return None
    return evaluation.teacher_score if evaluation.teacher_score is not None else evaluation.final_score


def _grade_for_percentage(percentage: float) -> str:
    from app.scoring import score_to_grade

    return score_to_grade(percentage / 10.0)


def _answer_entry(question, evaluation) -> dict:
    entry = {
        "number": question.number,
        "label": question.label,
        "question": question.question,
        "max_marks": question.max_marks,
    }
    if evaluation is None:
        return {**entry, "status": "unanswered", "marks": 0.0, "evaluation_id": None,
                "needs_review": False, "reviewed": False}
    score = effective_score(evaluation) or 0.0
    feedback = evaluation.feedback_json or {}
    scores = evaluation.scores_json or {}
    return {
        **entry,
        "status": "graded",
        "evaluation_id": evaluation.id,
        "student_answer": evaluation.student_answer,
        "score_10": round(score, 2),
        "ai_score_10": evaluation.final_score,
        "marks": round(score / 10.0 * question.max_marks, 2),
        "grade": _grade_for_percentage(score * 10),
        "confidence": evaluation.confidence_score,
        "needs_review": bool(evaluation.needs_review),
        "reviewed": evaluation.teacher_score is not None,
        "review_status": evaluation.review_status,
        "teacher_feedback": evaluation.teacher_feedback,
        "summary": feedback.get("summary", ""),
        "strengths": feedback.get("strengths", []),
        "missing_concepts": feedback.get("missing_concepts", []),
        "improvement_tips": feedback.get("improvement_tips", []),
        "criteria": scores.get("criteria_scores", []),
        "evaluation_method": evaluation.evaluation_method,
    }


def _summarize(exam, submission) -> dict:
    by_question = {e.exam_question_id: e for e in submission.evaluations}
    answers = [_answer_entry(q, by_question.get(q.id)) for q in exam.questions]
    total = round(sum(a["marks"] for a in answers), 2)
    max_total = round(sum(q.max_marks for q in exam.questions), 2)
    percentage = round(total / max_total * 100, 1) if max_total else 0.0
    return {
        "id": submission.id,
        "exam": {"id": exam.id, "title": exam.title, "subject": exam.subject},
        "student": submission.student.to_dict() if submission.student else None,
        "created_at": submission.created_at.isoformat() if submission.created_at else None,
        "source": submission.source,
        "filename": submission.filename,
        "ocr": submission.ocr_json,
        "unmatched": submission.unmatched_json or [],
        "answers": answers,
        "total_marks": total,
        "max_total": max_total,
        "percentage": percentage,
        "grade": _grade_for_percentage(percentage),
        "needs_review_count": sum(1 for a in answers if a["needs_review"]),
        "unanswered_count": sum(1 for a in answers if a["status"] == "unanswered"),
    }


def submission_detail(submission_id: str) -> dict:
    from database.exam_repository import ExamRepository

    submission = ExamRepository.get_submission(submission_id)
    if submission is None:
        raise LookupError("Submission not found.")
    return _summarize(get_exam_or_error(submission.exam_id), submission)


def list_submission_summaries(exam_id: str) -> list:
    from database.exam_repository import ExamRepository

    exam = get_exam_or_error(exam_id)
    return [_summarize(exam, s) for s in ExamRepository.list_submissions(exam_id)]


def gradebook_csv(exam_id: str) -> str:
    exam = get_exam_or_error(exam_id)
    summaries = list_submission_summaries(exam_id)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Student", "Roll number"]
        + [f"{q.label} (/{q.max_marks:g})" for q in exam.questions]
        + [f"Total (/{sum(q.max_marks for q in exam.questions):g})", "Percentage", "Grade",
           "Answers needing review", "Submitted at"]
    )
    for s in summaries:
        writer.writerow(
            [s["student"]["name"], s["student"].get("roll_number") or ""]
            + [a["marks"] if a["status"] == "graded" else "—" for a in s["answers"]]
            + [s["total_marks"], s["percentage"], s["grade"], s["needs_review_count"], s["created_at"]]
        )
    return output.getvalue()


# ─────────────────────────────────────────────
# Class analytics
# ─────────────────────────────────────────────

def class_analytics(exam_id: str) -> dict:
    from config import get_settings

    exam = get_exam_or_error(exam_id)
    summaries = list_submission_summaries(exam_id)
    questions = [{"number": q.number, "label": q.label, "max_marks": q.max_marks} for q in exam.questions]
    if not summaries:
        return {"exam": exam.to_dict(include_questions=False), "students": [], "questions": questions,
                "question_matrix": [], "criteria_columns": [], "criteria_matrix": [], "summary": {},
                "weakest_criteria": [], "missed_concepts": [], "question_averages": []}

    students = [s["student"]["name"] for s in summaries]
    question_matrix = [
        [round(a["marks"] / a["max_marks"] * 100, 1) if a["status"] == "graded" else 0.0 for a in s["answers"]]
        for s in summaries
    ]

    # Criterion-level mastery: one column per (question, rubric criterion).
    columns, column_index, cells = [], {}, {}
    concept_counts: dict = {}
    for row, summary in enumerate(summaries):
        for answer in summary["answers"]:
            for criterion in answer.get("criteria") or []:
                name = str(criterion.get("criterion", "")).strip()
                key = (answer["number"], " ".join(name.lower().split()))
                if not name:
                    continue
                if key not in column_index:
                    column_index[key] = len(columns)
                    columns.append({"question": answer["label"], "criterion": name})
                cells[(row, column_index[key])] = round(float(criterion.get("score", 0)) * 10, 1)
            for concept in answer.get("missing_concepts") or []:
                concept_key = str(concept).strip().lower()
                if concept_key:
                    entry = concept_counts.setdefault(concept_key, {"concept": str(concept).strip(), "count": 0, "students": []})
                    entry["count"] += 1
                    entry["students"].append(summary["student"]["name"])
    criteria_matrix = [[cells.get((r, c)) for c in range(len(columns))] for r in range(len(summaries))]

    criterion_stats = []
    for c, column in enumerate(columns):
        values = [row[c] for row in criteria_matrix if row[c] is not None]
        if values:
            criterion_stats.append({**column, "average": round(statistics.mean(values), 1), "students": len(values)})
    criterion_stats.sort(key=lambda item: item["average"])

    percentages = [s["percentage"] for s in summaries]
    pass_mark = get_settings().pass_mark_percent
    grades: dict = {}
    for s in summaries:
        grades[s["grade"]] = grades.get(s["grade"], 0) + 1

    question_averages = []
    for i, q in enumerate(questions):
        column = [row[i] for row in question_matrix]
        question_averages.append({**q, "average": round(statistics.mean(column), 1)})

    return {
        "exam": exam.to_dict(include_questions=False),
        "students": students,
        "questions": questions,
        "question_matrix": question_matrix,
        "criteria_columns": columns,
        "criteria_matrix": criteria_matrix,
        "summary": {
            "students": len(summaries),
            "average_percentage": round(statistics.mean(percentages), 1),
            "median_percentage": round(statistics.median(percentages), 1),
            "highest_percentage": max(percentages),
            "lowest_percentage": min(percentages),
            "pass_mark_percent": pass_mark,
            "pass_rate": round(sum(p >= pass_mark for p in percentages) / len(percentages) * 100, 1),
            "grade_distribution": grades,
            "answers_needing_review": sum(s["needs_review_count"] for s in summaries),
        },
        "question_averages": question_averages,
        "weakest_criteria": criterion_stats[:8],
        "missed_concepts": sorted(concept_counts.values(), key=lambda e: -e["count"])[:10],
    }


# ─────────────────────────────────────────────
# Copy check between students
# ─────────────────────────────────────────────

_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list:
    return _TOKEN.findall((text or "").lower())


def _shingles(tokens: list, n: int = 3) -> set:
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def _shared_phrases(a: list, b: list, min_len: int = 4, limit: int = 5) -> list:
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    phrases = [" ".join(a[blk.a:blk.a + blk.size]) for blk in blocks if blk.size >= min_len]
    return sorted(phrases, key=len, reverse=True)[:limit]


def compare_answers(answer_a: str, answer_b: str, model_answer: str, cosine: float, settings) -> Optional[dict]:
    """Return a flag dict if two answers look copied from each other, else None."""
    tokens_a, tokens_b = _tokens(answer_a), _tokens(answer_b)
    if min(len(tokens_a), len(tokens_b)) < settings.copy_check_min_words:
        return None
    from_model = _shingles(_tokens(model_answer))
    shingles_a = _shingles(tokens_a) - from_model
    shingles_b = _shingles(tokens_b) - from_model
    if not shingles_a or not shingles_b:
        return None
    overlap = len(shingles_a & shingles_b) / min(len(shingles_a), len(shingles_b))
    suspicious = overlap >= settings.copy_check_phrase_overlap or (
        cosine >= settings.copy_check_cosine and overlap >= 0.2
    )
    if not suspicious:
        return None
    return {
        "phrase_overlap": round(overlap, 3),
        "cosine": round(cosine, 3),
        "shared_phrases": _shared_phrases(tokens_a, tokens_b),
    }


def copy_check(exam_id: str) -> dict:
    """Pairs of students with suspiciously similar answers, per question."""
    import numpy as np

    from app import embedding
    from config import get_settings

    settings = get_settings()
    exam = get_exam_or_error(exam_id)
    summaries = list_submission_summaries(exam_id)
    flags = []
    for index, question in enumerate(exam.questions):
        answered = [
            (s["student"]["name"], s["id"], s["answers"][index]["student_answer"])
            for s in summaries if s["answers"][index]["status"] == "graded"
        ]
        if len(answered) < 2:
            continue
        vectors = np.asarray(embedding.get_embeddings_batch([a[2] for a in answered]), dtype=float)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        vectors = vectors / np.where(norms == 0, 1, norms)
        for (i, a), (j, b) in combinations(enumerate(answered), 2):
            cosine = float(vectors[i] @ vectors[j])
            flag = compare_answers(a[2], b[2], question.model_answer, cosine, settings)
            if flag:
                flags.append({
                    "question": question.label,
                    "student_a": a[0], "submission_a": a[1],
                    "student_b": b[0], "submission_b": b[1],
                    **flag,
                })
    flags.sort(key=lambda f: -f["phrase_overlap"])
    return {
        "exam_id": exam.id,
        "students": len(summaries),
        "pairs_flagged": len(flags),
        "thresholds": {
            "phrase_overlap": settings.copy_check_phrase_overlap,
            "cosine": settings.copy_check_cosine,
            "min_words": settings.copy_check_min_words,
        },
        "flags": flags,
    }
