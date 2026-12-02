"""
database/exam_repository.py
---------------------------
Data access for exams, questions, students and submissions.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import selectinload

from database.models import Evaluation, Exam, ExamQuestion, Student, Submission
from database.session import get_session


class ExamRepository:

    # ── Exams ────────────────────────────────

    @staticmethod
    def create_exam(title: str, questions: list, subject=None, description=None, collection=None) -> Exam:
        with get_session() as session:
            exam = Exam(title=title, subject=subject, description=description, collection=collection)
            for q in questions:
                exam.questions.append(ExamQuestion(
                    number=int(q["number"]),
                    question=q["question"],
                    model_answer=q["model_answer"],
                    rubric=q.get("rubric") or None,
                    max_marks=float(q.get("max_marks") or 10.0),
                ))
            session.add(exam)
            session.flush()
            exam_id = exam.id
        return ExamRepository.get_exam(exam_id)

    @staticmethod
    def get_exam(exam_id: str) -> Optional[Exam]:
        with get_session() as session:
            exam = (
                session.query(Exam)
                .options(selectinload(Exam.questions))
                .filter(Exam.id == exam_id)
                .first()
            )
            if exam:
                session.expunge_all()
            return exam

    @staticmethod
    def list_exams() -> list:
        with get_session() as session:
            exams = session.query(Exam).options(selectinload(Exam.questions)).order_by(desc(Exam.created_at)).all()
            counts = dict(
                session.query(Submission.exam_id, func.count(Submission.id)).group_by(Submission.exam_id).all()
            )
            result = []
            for exam in exams:
                data = exam.to_dict(include_questions=False)
                data["question_count"] = len(exam.questions)
                data["total_marks"] = round(sum(q.max_marks for q in exam.questions), 2)
                data["submission_count"] = counts.get(exam.id, 0)
                result.append(data)
            return result

    @staticmethod
    def update_question(exam_id: str, number: int, **fields) -> Optional[ExamQuestion]:
        with get_session() as session:
            question = (
                session.query(ExamQuestion)
                .filter(ExamQuestion.exam_id == exam_id, ExamQuestion.number == number)
                .first()
            )
            if question is None:
                return None
            for key in ("question", "model_answer", "rubric", "max_marks"):
                if key in fields and fields[key] is not None:
                    setattr(question, key, fields[key])
            session.flush()
            session.expunge(question)
            return question

    @staticmethod
    def delete_exam(exam_id: str) -> bool:
        """Delete an exam with its questions, submissions and their evaluations."""
        with get_session() as session:
            exam = session.query(Exam).filter(Exam.id == exam_id).first()
            if exam is None:
                return False
            submission_ids = [s.id for s in session.query(Submission.id).filter(Submission.exam_id == exam_id)]
            if submission_ids:
                session.query(Evaluation).filter(Evaluation.submission_id.in_(submission_ids)).delete(
                    synchronize_session=False
                )
                session.query(Submission).filter(Submission.id.in_(submission_ids)).delete(
                    synchronize_session=False
                )
            session.delete(exam)
            return True

    # ── Students ─────────────────────────────

    @staticmethod
    def get_or_create_student(name: str, roll_number: Optional[str] = None) -> Student:
        """Match by roll number when given, otherwise by name among students without one."""
        name = " ".join(name.split())
        roll_number = (roll_number or "").strip() or None
        with get_session() as session:
            query = session.query(Student)
            if roll_number:
                student = query.filter(Student.roll_number == roll_number).first()
            else:
                student = (
                    query.filter(Student.roll_number.is_(None))
                    .filter(func.lower(Student.name) == name.lower())
                    .first()
                )
            if student is None:
                student = Student(name=name, roll_number=roll_number)
                session.add(student)
                session.flush()
            session.expunge(student)
            return student

    # ── Submissions ──────────────────────────

    @staticmethod
    def create_submission(**fields) -> str:
        with get_session() as session:
            submission = Submission(**fields)
            session.add(submission)
            session.flush()
            return submission.id

    @staticmethod
    def get_submission(submission_id: str) -> Optional[Submission]:
        with get_session() as session:
            submission = (
                session.query(Submission)
                .options(selectinload(Submission.student), selectinload(Submission.evaluations))
                .filter(Submission.id == submission_id)
                .first()
            )
            if submission:
                session.expunge_all()
            return submission

    @staticmethod
    def list_submissions(exam_id: str) -> list:
        with get_session() as session:
            submissions = (
                session.query(Submission)
                .options(selectinload(Submission.student), selectinload(Submission.evaluations))
                .filter(Submission.exam_id == exam_id)
                .order_by(Submission.created_at)
                .all()
            )
            session.expunge_all()
            return submissions

    @staticmethod
    def delete_submission(submission_id: str) -> bool:
        with get_session() as session:
            submission = session.query(Submission).filter(Submission.id == submission_id).first()
            if submission is None:
                return False
            session.query(Evaluation).filter(Evaluation.submission_id == submission_id).delete(
                synchronize_session=False
            )
            session.delete(submission)
            return True
