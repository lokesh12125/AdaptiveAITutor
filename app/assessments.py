"""
app/assessments.py
------------------
Placement-prep flow: question bank → assignments → student attempts.

* Teachers keep a bank of questions (topic, difficulty, marks, reference
  answer, key points, rubric weights, marking notes).
* Teachers publish assignments (a set of questions, optional due date).
* Students answer assigned questions, or practise questions marked for
  practice; each answer is evaluated on the rubric and stored as an Attempt.
* Duplicate submissions (the same text twice) return the existing result;
  a second, different answer is refused unless the assignment allows
  re-submission (then the latest attempt counts).
* A teacher's review of an attempt's evaluation overrides its marks.

Students never see answer keys, other students' answers, or teacher-only
integrity details; the model answer is shown after submission only when the
assignment allows it.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import desc
from sqlalchemy.orm import selectinload

from database.models import Assignment, AssignmentQuestion, Attempt, Evaluation, Question, User
from database.session import get_session

PLACEMENT_TOPICS = (
    "Data Structures & Algorithms",
    "Object-Oriented Programming",
    "Database Management Systems",
    "Operating Systems",
    "Computer Networks",
    "System Design",
    "Software Engineering",
    "HR & Behavioural",
)


class AssessmentError(ValueError):
    """Invalid input (HTTP 400)."""


class Conflict(AssessmentError):
    """The action conflicts with existing state (HTTP 409)."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _answer_hash(answer: str) -> str:
    return hashlib.sha256(" ".join(answer.split()).lower().encode("utf-8")).hexdigest()


# ─────────────────────────────────────────────
# Question bank
# ─────────────────────────────────────────────

def _validate_question(data: dict, partial: bool = False) -> dict:
    from app.rubric import DIFFICULTIES, RubricError, normalize_weights

    clean = {}
    if not partial or "text" in data:
        text = (data.get("text") or "").strip()
        if len(text) < 10:
            raise AssessmentError("The question needs at least 10 characters.")
        clean["text"] = text
    if not partial or "topic" in data:
        topic = (data.get("topic") or "").strip()
        if not topic:
            raise AssessmentError("Choose a topic.")
        clean["topic"] = topic[:100]
    if not partial or "difficulty" in data:
        difficulty = data.get("difficulty") or "medium"
        if difficulty not in DIFFICULTIES:
            raise AssessmentError(f"Difficulty must be one of: {', '.join(DIFFICULTIES)}.")
        clean["difficulty"] = difficulty
    if not partial or "max_marks" in data:
        marks = float(data.get("max_marks") or 10)
        if not 0 < marks <= 1000:
            raise AssessmentError("Marks must be between 0 and 1000.")
        clean["max_marks"] = marks
    if "key_points" in data:
        points = [str(p).strip() for p in (data.get("key_points") or []) if str(p).strip()]
        if len(points) > 20:
            raise AssessmentError("At most 20 key points.")
        clean["key_points"] = points
    if "weights" in data:
        try:
            clean["weights"] = normalize_weights(data["weights"]) if data.get("weights") else None
        except RubricError as exc:
            raise AssessmentError(str(exc)) from exc
    for key in ("reference_answer", "notes"):
        if key in data:
            value = (data.get(key) or "").strip()
            clean[key] = value or None
    for key in ("reference_is_ai", "is_practice", "is_archived"):
        if key in data and data[key] is not None:
            clean[key] = bool(data[key])
    return clean


def create_question(data: dict, created_by: Optional[str]) -> dict:
    fields = _validate_question(data)
    with get_session() as session:
        question = Question(created_by=created_by, **fields)
        session.add(question)
        session.flush()
        return question.to_dict()


def update_question(question_id: str, data: dict) -> Optional[dict]:
    fields = _validate_question(data, partial=True)
    with get_session() as session:
        question = session.get(Question, question_id)
        if question is None:
            return None
        for key, value in fields.items():
            setattr(question, key, value)
        session.flush()
        return question.to_dict()


def get_question(question_id: str) -> Optional[Question]:
    with get_session() as session:
        question = session.get(Question, question_id)
        if question:
            session.expunge(question)
        return question


def list_questions(topic: Optional[str] = None, difficulty: Optional[str] = None, search: Optional[str] = None,
                   practice_only: bool = False, include_archived: bool = False,
                   include_answer_key: bool = True) -> list:
    with get_session() as session:
        query = session.query(Question)
        if not include_archived:
            query = query.filter(Question.is_archived.is_(False))
        if practice_only:
            query = query.filter(Question.is_practice.is_(True))
        if topic:
            query = query.filter(Question.topic == topic)
        if difficulty:
            query = query.filter(Question.difficulty == difficulty)
        if search:
            query = query.filter(Question.text.ilike(f"%{search}%"))
        questions = query.order_by(Question.topic, desc(Question.created_at)).all()
        counts = _attempt_counts(session, [q.id for q in questions])
        result = []
        for q in questions:
            item = q.to_dict(include_answer_key=include_answer_key)
            item["attempts"] = counts.get(q.id, 0)
            result.append(item)
        return result


def _attempt_counts(session, question_ids: list) -> dict:
    from sqlalchemy import func

    if not question_ids:
        return {}
    rows = (session.query(Attempt.question_id, func.count(Attempt.id))
            .filter(Attempt.question_id.in_(question_ids)).group_by(Attempt.question_id).all())
    return dict(rows)


def topics() -> list:
    with get_session() as session:
        used = {t for (t,) in session.query(Question.topic).distinct().all() if t}
    return sorted(set(PLACEMENT_TOPICS) | used)


# ─────────────────────────────────────────────
# Assignments
# ─────────────────────────────────────────────

def _parse_due(value) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        due = value
    else:
        try:
            due = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise AssessmentError("Due date must be an ISO date-time.") from exc
    if due.tzinfo is not None:
        due = due.astimezone(timezone.utc).replace(tzinfo=None)
    return due


def create_assignment(data: dict, created_by: Optional[str]) -> dict:
    title = (data.get("title") or "").strip()
    question_ids = list(dict.fromkeys(data.get("question_ids") or []))
    if not title:
        raise AssessmentError("Give the assignment a title.")
    if not question_ids:
        raise AssessmentError("Add at least one question.")
    with get_session() as session:
        found = {q.id for q in session.query(Question).filter(Question.id.in_(question_ids),
                                                               Question.is_archived.is_(False))}
        missing = [q for q in question_ids if q not in found]
        if missing:
            raise AssessmentError(f"{len(missing)} question(s) do not exist or are archived.")
        assignment = Assignment(
            title=title[:200], description=(data.get("description") or "").strip() or None,
            created_by=created_by, due_at=_parse_due(data.get("due_at")),
            allow_resubmission=bool(data.get("allow_resubmission", False)),
            reveal_model_answer=bool(data.get("reveal_model_answer", True)),
        )
        for position, qid in enumerate(question_ids):
            assignment.items.append(AssignmentQuestion(question_id=qid, position=position))
        if data.get("publish"):
            assignment.is_published, assignment.published_at = True, _now()
        session.add(assignment)
        session.flush()
        assignment_id = assignment.id
    return assignment_detail(assignment_id, teacher=True)


def update_assignment(assignment_id: str, data: dict) -> Optional[dict]:
    with get_session() as session:
        assignment = session.get(Assignment, assignment_id)
        if assignment is None:
            return None
        if "title" in data and data["title"] is not None:
            if not data["title"].strip():
                raise AssessmentError("Give the assignment a title.")
            assignment.title = data["title"].strip()[:200]
        if "description" in data:
            assignment.description = (data.get("description") or "").strip() or None
        if "due_at" in data:
            assignment.due_at = _parse_due(data.get("due_at"))
        for key in ("allow_resubmission", "reveal_model_answer"):
            if data.get(key) is not None:
                setattr(assignment, key, bool(data[key]))
        if data.get("published") is not None:
            assignment.is_published = bool(data["published"])
            if assignment.is_published and assignment.published_at is None:
                assignment.published_at = _now()
    return assignment_detail(assignment_id, teacher=True)


def delete_assignment(assignment_id: str) -> bool:
    with get_session() as session:
        assignment = session.get(Assignment, assignment_id)
        if assignment is None:
            return False
        if session.query(Attempt).filter(Attempt.assignment_id == assignment_id).count():
            raise Conflict("Students have already answered this assignment. Unpublish it instead.")
        session.delete(assignment)
        return True


def _load_assignment(session, assignment_id: str) -> Optional[Assignment]:
    return (session.query(Assignment)
            .options(selectinload(Assignment.items).selectinload(AssignmentQuestion.question))
            .filter(Assignment.id == assignment_id).first())


def _assignment_summary(a: Assignment) -> dict:
    return {
        "id": a.id, "title": a.title, "description": a.description,
        "due_at": a.due_at.isoformat() if a.due_at else None,
        "is_published": bool(a.is_published), "allow_resubmission": bool(a.allow_resubmission),
        "reveal_model_answer": bool(a.reveal_model_answer),
        "question_count": len(a.items),
        "total_marks": round(sum(i.question.max_marks for i in a.items), 2),
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "is_overdue": bool(a.due_at and _now() > a.due_at),
    }


def list_assignments(published_only: bool = False, student_id: Optional[str] = None) -> list:
    with get_session() as session:
        query = (session.query(Assignment)
                 .options(selectinload(Assignment.items).selectinload(AssignmentQuestion.question)))
        if published_only:
            query = query.filter(Assignment.is_published.is_(True))
        assignments = query.order_by(desc(Assignment.created_at)).all()
        result = []
        for a in assignments:
            item = _assignment_summary(a)
            if student_id:
                done = {qid for (qid,) in session.query(Attempt.question_id)
                        .filter(Attempt.assignment_id == a.id, Attempt.student_id == student_id).distinct()}
                item["answered"] = len(done)
            else:
                item["submissions"] = (session.query(Attempt.student_id)
                                       .filter(Attempt.assignment_id == a.id).distinct().count())
            result.append(item)
        return result


def assignment_detail(assignment_id: str, teacher: bool, student_id: Optional[str] = None) -> Optional[dict]:
    with get_session() as session:
        a = _load_assignment(session, assignment_id)
        if a is None or (not teacher and not a.is_published):
            return None
        data = _assignment_summary(a)
        latest = _latest_attempts(session, assignment_id, student_id) if student_id else {}
        data["questions"] = []
        for item in a.items:
            q = item.question.to_dict(include_answer_key=teacher)
            if student_id:
                attempt = latest.get(item.question_id)
                q["my_attempt"] = _attempt_brief(attempt) if attempt else None
            data["questions"].append(q)
        return data


def _latest_attempts(session, assignment_id: str, student_id: Optional[str]) -> dict:
    query = (session.query(Attempt).options(selectinload(Attempt.evaluation))
             .filter(Attempt.assignment_id == assignment_id))
    if student_id:
        query = query.filter(Attempt.student_id == student_id)
    latest: dict = {}
    for attempt in query.order_by(Attempt.created_at):
        latest[attempt.question_id if student_id else (attempt.student_id, attempt.question_id)] = attempt
    return latest


# ─────────────────────────────────────────────
# Attempts
# ─────────────────────────────────────────────

def _final_marks(evaluation: Evaluation, max_marks: float) -> Optional[float]:
    if evaluation is None:
        return None
    score = evaluation.teacher_score if evaluation.teacher_score is not None else evaluation.final_score
    return None if score is None else round(score / 10 * max_marks, 2)


def _attempt_brief(attempt: Attempt) -> dict:
    e = attempt.evaluation
    max_marks = (e.max_marks if e and e.max_marks else None) or 10.0
    return {
        "id": attempt.id,
        "attempt_number": attempt.attempt_number,
        "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
        "marks": _final_marks(e, max_marks),
        "max_marks": max_marks,
        "percentage": round(_final_marks(e, max_marks) / max_marks * 100, 1) if e and e.final_score is not None else None,
        "verdict": e.verdict if e else None,
        "needs_review": bool(e.needs_review) if e else False,
        "reviewed": bool(e and e.teacher_score is not None),
    }


def submit_attempt(student, question_id: str, answer: str, assignment_id: Optional[str] = None,
                   provider: Optional[str] = None) -> dict:
    """Evaluate a student's answer and store it. Returns {"attempt", "duplicate"}."""
    from app.evaluator import evaluate_answer

    with get_session() as session:
        question = session.get(Question, question_id)
        if question is None or question.is_archived:
            raise LookupError("Question not found.")
        assignment = None
        if assignment_id:
            assignment = _load_assignment(session, assignment_id)
            if assignment is None or not assignment.is_published:
                raise LookupError("Assignment not found.")
            if question_id not in {i.question_id for i in assignment.items}:
                raise LookupError("That question is not part of this assignment.")
            if assignment.due_at and _now() > assignment.due_at:
                raise AssessmentError("The due date for this assignment has passed.")
        elif not question.is_practice and not student.at_least("teacher"):
            raise LookupError("Question not found.")

        digest = _answer_hash(answer)
        previous = (session.query(Attempt)
                    .filter(Attempt.student_id == student.id, Attempt.question_id == question_id,
                            Attempt.assignment_id == assignment_id)
                    .order_by(desc(Attempt.created_at)).all())
        same = next((a for a in previous if a.answer_hash == digest), None)
        if same is not None:
            return {"attempt": attempt_detail(same.id, viewer=student), "duplicate": True}
        if previous and assignment is not None and not assignment.allow_resubmission:
            raise Conflict("You have already answered this question, and this assignment does not allow re-submission.")

        peers = [(a.id, a.answer) for a in session.query(Attempt)
                 .filter(Attempt.question_id == question_id, Attempt.student_id != student.id)
                 .order_by(desc(Attempt.created_at)).limit(200)]
        snapshot = question.to_dict()
        attempt_number = len(previous) + 1

    result = evaluate_answer(
        question=snapshot["text"],
        model_answer=snapshot["reference_answer"],
        student_answer=answer,
        rubric=snapshot["notes"],
        key_points=snapshot["key_points"],
        topic=snapshot["topic"],
        difficulty=snapshot["difficulty"],
        max_marks=snapshot["max_marks"],
        weights=snapshot["weights"] if snapshot["custom_weights"] else None,
        user_id=student.id,
        provider=provider,
        compare_with=peers,
    )
    if "error" in result:
        if result.get("error_type") == "validation":
            raise AssessmentError(result["error"])
        raise EvaluationUnavailable(result["error"], result.get("error_type"))

    flags = None
    if (result.get("screening") or {}).get("copied_peer_id"):
        flags = {"copied_from_attempt": result["screening"]["copied_peer_id"]}
    with get_session() as session:
        attempt = Attempt(student_id=student.id, question_id=question_id, assignment_id=assignment_id,
                          answer=answer.strip(), answer_hash=digest, attempt_number=attempt_number,
                          evaluation_id=result.get("evaluation_id"), flags_json=flags)
        session.add(attempt)
        session.flush()
        attempt_id = attempt.id
    return {"attempt": attempt_detail(attempt_id, viewer=student), "duplicate": False}


class EvaluationUnavailable(RuntimeError):
    def __init__(self, message: str, error_type: Optional[str]) -> None:
        super().__init__(message)
        self.error_type = error_type


def attempt_detail(attempt_id: str, viewer) -> Optional[dict]:
    """Full attempt with its evaluation; sanitised when the viewer is a student."""
    with get_session() as session:
        attempt = (session.query(Attempt)
                   .options(selectinload(Attempt.question), selectinload(Attempt.evaluation),
                            selectinload(Attempt.student))
                   .filter(Attempt.id == attempt_id).first())
        if attempt is None:
            return None
        is_teacher = viewer.at_least("teacher")
        if not is_teacher and attempt.student_id != viewer.id:
            return None
        assignment = session.get(Assignment, attempt.assignment_id) if attempt.assignment_id else None
        e = attempt.evaluation
        question = attempt.question
        evaluation = e.to_dict() if e else {}
        data = {
            **_attempt_brief(attempt),
            "question": question.to_dict(include_answer_key=is_teacher),
            "assignment": {"id": assignment.id, "title": assignment.title} if assignment else None,
            "answer": attempt.answer,
            "student": {"id": attempt.student.id, "name": attempt.student.display_name,
                        "username": attempt.student.username} if attempt.student else None,
            "evaluation": _sanitize_evaluation(evaluation, is_teacher,
                                               reveal=(assignment is None or assignment.reveal_model_answer)),
        }
        if is_teacher:
            data["flags"] = attempt.flags_json or {}
        return data


def _sanitize_evaluation(evaluation: dict, is_teacher: bool, reveal: bool) -> dict:
    if not evaluation or is_teacher:
        return evaluation
    feedback = dict(evaluation.get("feedback") or {})
    if not reveal:
        feedback["model_answer"] = ""
    integrity = evaluation.get("integrity") or {}
    return {
        "id": evaluation.get("id"),
        "final_score": evaluation.get("final_score"),
        "grade": evaluation.get("grade"),
        "confidence_score": evaluation.get("confidence_score"),
        "scores": {k: v for k, v in (evaluation.get("scores") or {}).items()
                   if k not in ("raw_cosine_similarity", "evaluation_trace")},
        "feedback": feedback,
        "review": evaluation.get("review"),
        "needs_review": bool(evaluation.get("needs_review")),
        "review_reasons": [r for r in integrity.get("review_reasons", []) if "student" not in r.lower()],
        "evaluation_method": evaluation.get("evaluation_method"),
        "created_at": evaluation.get("created_at"),
    }


def student_evaluation_view(evaluation: dict) -> dict:
    """
    What a student may see of their own stored evaluation (used by the generic
    /api/evaluations endpoints). The model answer is withheld when it belongs to
    an assignment set to not reveal it, and integrity internals are dropped.
    """
    with get_session() as session:
        attempt = session.query(Attempt).filter(Attempt.evaluation_id == evaluation.get("id")).first()
        assignment = session.get(Assignment, attempt.assignment_id) if attempt and attempt.assignment_id else None
        reveal = assignment is None or bool(assignment.reveal_model_answer)
    view = _sanitize_evaluation(evaluation, is_teacher=False, reveal=reveal)
    view["question"] = evaluation.get("question")
    view["student_answer"] = evaluation.get("student_answer")
    view["model_answer"] = evaluation.get("model_answer") if reveal else ""
    return view


def list_attempts(viewer, student_id: Optional[str] = None, question_id: Optional[str] = None,
                  assignment_id: Optional[str] = None, limit: int = 50) -> list:
    with get_session() as session:
        query = (session.query(Attempt)
                 .options(selectinload(Attempt.question), selectinload(Attempt.evaluation),
                          selectinload(Attempt.student)))
        if not viewer.at_least("teacher"):
            query = query.filter(Attempt.student_id == viewer.id)
        elif student_id:
            query = query.filter(Attempt.student_id == student_id)
        if question_id:
            query = query.filter(Attempt.question_id == question_id)
        if assignment_id:
            query = query.filter(Attempt.assignment_id == assignment_id)
        rows = query.order_by(desc(Attempt.created_at)).limit(limit).all()
        titles = dict(session.query(Assignment.id, Assignment.title)
                      .filter(Assignment.id.in_({r.assignment_id for r in rows if r.assignment_id})).all())
        return [{
            **_attempt_brief(r),
            "question_id": r.question_id,
            "question": r.question.text if r.question else "",
            "topic": r.question.topic if r.question else None,
            "difficulty": r.question.difficulty if r.question else None,
            "assignment_id": r.assignment_id,
            "assignment_title": titles.get(r.assignment_id),
            "student_name": r.student.display_name if r.student else None,
        } for r in rows]


# ─────────────────────────────────────────────
# Teacher views and progress
# ─────────────────────────────────────────────

def assignment_submissions(assignment_id: str) -> Optional[dict]:
    """Students × questions grid of latest attempts for one assignment."""
    with get_session() as session:
        a = _load_assignment(session, assignment_id)
        if a is None:
            return None
        latest = _latest_attempts(session, assignment_id, None)
        student_ids = sorted({sid for sid, _ in latest})
        students = {u.id: u for u in session.query(User).filter(User.id.in_(student_ids))}
        questions = [i.question for i in a.items]
        rows = []
        for sid in student_ids:
            cells, total, max_total = [], 0.0, 0.0
            for q in questions:
                attempt = latest.get((sid, q.id))
                brief = _attempt_brief(attempt) if attempt else None
                cells.append(brief)
                max_total += q.max_marks
                total += (brief or {}).get("marks") or 0.0
            user = students.get(sid)
            rows.append({
                "student": {"id": sid, "name": user.display_name if user else "Unknown",
                            "username": user.username if user else None},
                "cells": cells,
                "total": round(total, 2), "max_total": round(max_total, 2),
                "percentage": round(total / max_total * 100, 1) if max_total else 0.0,
                "needs_review": sum(1 for c in cells if c and c["needs_review"]),
            })
        return {
            "assignment": _assignment_summary(a),
            "questions": [{"id": q.id, "text": q.text, "topic": q.topic, "max_marks": q.max_marks} for q in questions],
            "rows": rows,
        }


def assignment_gradebook_csv(assignment_id: str) -> Optional[str]:
    """The submissions grid as CSV: one row per student, marks per question, total."""
    import csv
    import io

    grid = assignment_submissions(assignment_id)
    if grid is None:
        return None
    out = io.StringIO()
    writer = csv.writer(out)
    questions = grid["questions"]
    writer.writerow(["Student", "Username"]
                    + [f"Q{i} (/{q['max_marks']:g})" for i, q in enumerate(questions, start=1)]
                    + [f"Total (/{sum(q['max_marks'] for q in questions):g})", "Percentage", "Answers needing review"])
    for row in grid["rows"]:
        writer.writerow([row["student"]["name"], row["student"]["username"] or ""]
                        + [("" if cell is None else cell["marks"]) for cell in row["cells"]]
                        + [row["total"], row["percentage"], row["needs_review"]])
    return out.getvalue()


def student_progress(student_id: str) -> dict:
    """Per-topic performance from each question's latest attempt, plus recent history."""
    with get_session() as session:
        attempts = (session.query(Attempt).options(selectinload(Attempt.question), selectinload(Attempt.evaluation))
                    .filter(Attempt.student_id == student_id).order_by(Attempt.created_at).all())
    latest: dict = {}
    for a in attempts:
        latest[(a.question_id, a.assignment_id)] = a
    by_topic: dict = {}
    verdicts: dict = {}
    for a in latest.values():
        brief = _attempt_brief(a)
        if brief["percentage"] is None:
            continue
        topic = a.question.topic if a.question else "Other"
        by_topic.setdefault(topic, []).append(brief["percentage"])
        if brief["verdict"]:
            verdicts[brief["verdict"]] = verdicts.get(brief["verdict"], 0) + 1
    topics_out = sorted(
        ({"topic": t, "average": round(sum(v) / len(v), 1), "answered": len(v)} for t, v in by_topic.items()),
        key=lambda x: x["average"],
    )
    recent = [{"created_at": a.created_at.isoformat(), **{k: v for k, v in _attempt_brief(a).items()
                                                         if k in ("percentage", "verdict")},
               "topic": a.question.topic if a.question else None} for a in attempts[-20:]]
    all_pct = [p for v in by_topic.values() for p in v]
    return {
        "answered": len(all_pct),
        "attempts": len(attempts),
        "average": round(sum(all_pct) / len(all_pct), 1) if all_pct else None,
        "topics": topics_out,
        "strongest": topics_out[-1]["topic"] if topics_out else None,
        "weakest": topics_out[0]["topic"] if topics_out else None,
        "verdicts": verdicts,
        "recent": recent,
    }


def teacher_overview() -> dict:
    from sqlalchemy import func

    with get_session() as session:
        today = _now().replace(hour=0, minute=0, second=0, microsecond=0)
        attempts_total = session.query(func.count(Attempt.id)).scalar() or 0
        attempts_today = session.query(func.count(Attempt.id)).filter(Attempt.created_at >= today).scalar() or 0
        students = session.query(func.count(User.id)).filter(User.role == "student").scalar() or 0
        questions = session.query(func.count(Question.id)).filter(Question.is_archived.is_(False)).scalar() or 0
        assignments = session.query(func.count(Assignment.id)).scalar() or 0
        published = session.query(func.count(Assignment.id)).filter(Assignment.is_published.is_(True)).scalar() or 0
        evaluated = (session.query(Evaluation.final_score, Evaluation.max_marks, Evaluation.verdict, Evaluation.topic,
                                   Evaluation.teacher_score)
                     .join(Attempt, Attempt.evaluation_id == Evaluation.id).all())
        pending = (session.query(func.count(Evaluation.id))
                   .join(Attempt, Attempt.evaluation_id == Evaluation.id)
                   .filter(Evaluation.needs_review.is_(True)).scalar() or 0)
    scores = [(t if t is not None else f) for f, _, _, _, t in evaluated if (t if t is not None else f) is not None]
    verdicts: dict = {}
    topic_scores: dict = {}
    for f, _, v, topic, t in evaluated:
        if v:
            verdicts[v] = verdicts.get(v, 0) + 1
        score = t if t is not None else f
        if topic and score is not None:
            topic_scores.setdefault(topic, []).append(score * 10)
    return {
        "students": students, "questions": questions, "assignments": assignments, "published": published,
        "attempts": attempts_total, "attempts_today": attempts_today, "pending_reviews": pending,
        "average_percentage": round(sum(scores) / len(scores) * 10, 1) if scores else None,
        "verdicts": verdicts,
        "topics": sorted(({"topic": k, "average": round(sum(v) / len(v), 1), "answers": len(v)}
                          for k, v in topic_scores.items()), key=lambda x: x["average"]),
    }
