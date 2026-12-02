"""
database/models.py
------------------
SQLAlchemy ORM models for ExplainGrade-AI.
Stores evaluations, users, documents, batch jobs, and activity logs.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    UniqueConstraint,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    JSON,
    ForeignKey,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""
    pass


class User(Base):
    """Registered user (teacher, student, or admin)."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(150), nullable=False)
    role = Column(String(20), nullable=False, default="student")  # teacher | student | admin
    email = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    # Tokens issued before this moment are rejected (set on password change).
    password_changed_at = Column(DateTime, nullable=True)
    last_login_at = Column(DateTime, nullable=True)

    evaluations = relationship("Evaluation", back_populates="user", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "email": self.email,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "is_active": self.is_active,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }


class Evaluation(Base):
    """Single answer evaluation record."""

    __tablename__ = "evaluations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    batch_job_id = Column(String(36), ForeignKey("batch_jobs.id"), nullable=True, index=True)
    # Set when the evaluation is one answer within an exam submission.
    submission_id = Column(String(36), ForeignKey("submissions.id"), nullable=True, index=True)
    exam_question_id = Column(String(36), ForeignKey("exam_questions.id"), nullable=True, index=True)

    # Input fields
    question = Column(Text, nullable=False)
    # Normalised-question hash, used to find teacher-graded answers to the same question.
    question_key = Column(String(40), nullable=True, index=True)
    model_answer = Column(Text, nullable=False)
    student_answer = Column(Text, nullable=False)
    rubric = Column(Text, nullable=True)
    collection = Column(String(64), nullable=True, index=True)

    # Score fields
    similarity_score = Column(Float, nullable=True)
    llm_score = Column(Float, nullable=True)
    final_score = Column(Float, nullable=True)
    confidence_score = Column(Float, nullable=True)
    grade = Column(String(5), nullable=True)
    concept_coverage = Column(Float, nullable=True)

    # Evaluation metadata
    evaluation_method = Column(String(30), nullable=True)
    processing_time_ms = Column(Float, nullable=True)
    status = Column(String(20), default="completed", nullable=False)
    needs_review = Column(Boolean, default=False, nullable=True, index=True)

    # Rich result data (JSON blobs)
    scores_json = Column(JSON, nullable=True)
    feedback_json = Column(JSON, nullable=True)
    concepts_json = Column(JSON, nullable=True)
    pipeline_trace_json = Column(JSON, nullable=True)
    retrieved_references_json = Column(JSON, nullable=True)
    integrity_json = Column(JSON, nullable=True)

    # Rubric evaluation summary (placement-prep upgrade), for filtering and analytics.
    verdict = Column(String(20), nullable=True, index=True)
    topic = Column(String(100), nullable=True, index=True)
    difficulty = Column(String(10), nullable=True)
    max_marks = Column(Float, nullable=True)

    # Teacher review: "pending" (flagged), "approved" (AI score accepted) or
    # "overridden" (teacher set their own score).
    review_status = Column(String(20), nullable=True, index=True)
    teacher_score = Column(Float, nullable=True)
    teacher_feedback = Column(Text, nullable=True)
    reviewed_by = Column(String(100), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)

    # Relationships
    user = relationship("User", back_populates="evaluations")
    batch_job = relationship("BatchJob", back_populates="evaluations")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "question": self.question,
            "model_answer": self.model_answer,
            "student_answer": self.student_answer,
            "rubric": self.rubric,
            "collection": self.collection,
            "similarity_score": self.similarity_score,
            "llm_score": self.llm_score,
            "final_score": self.final_score,
            "confidence_score": self.confidence_score,
            "grade": self.grade,
            "concept_coverage": self.concept_coverage,
            "evaluation_method": self.evaluation_method,
            "processing_time_ms": self.processing_time_ms,
            "status": self.status,
            "needs_review": bool(self.needs_review),
            "integrity": self.integrity_json,
            "review": self.review_dict(),
            "scores": self.scores_json,
            "feedback": self.feedback_json,
            "concepts": self.concepts_json,
            "pipeline_trace": self.pipeline_trace_json,
            "retrieved_references": self.retrieved_references_json,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def review_dict(self) -> dict:
        return {
            "status": self.review_status,
            "teacher_score": self.teacher_score,
            "teacher_feedback": self.teacher_feedback,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
        }

    def to_summary_dict(self) -> dict:
        """Lightweight dict for tables and lists."""
        return {
            "id": self.id,
            "question": (self.question[:80] + "...") if self.question and len(self.question) > 80 else self.question,
            "final_score": self.final_score,
            "grade": self.grade,
            "confidence_score": self.confidence_score,
            "evaluation_method": self.evaluation_method,
            "processing_time_ms": self.processing_time_ms,
            "status": self.status,
            "needs_review": bool(self.needs_review),
            "review_status": self.review_status,
            "teacher_score": self.teacher_score,
            "verdict": self.verdict,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "max_marks": self.max_marks,
            "collection": self.collection,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Document(Base):
    """Indexed teacher/reference document."""

    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    filename = Column(String(500), nullable=False)
    collection = Column(String(64), nullable=True, index=True)
    source = Column(String(500), nullable=True)
    file_type = Column(String(20), nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    chunk_count = Column(Integer, default=0, nullable=False)
    characters_extracted = Column(Integer, default=0, nullable=False)
    chunk_size = Column(Integer, nullable=True)
    overlap = Column(Integer, nullable=True)
    status = Column(String(20), default="indexed", nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "filename": self.filename,
            "collection": self.collection,
            "source": self.source,
            "file_type": self.file_type,
            "file_size_bytes": self.file_size_bytes,
            "chunk_count": self.chunk_count,
            "characters_extracted": self.characters_extracted,
            "chunk_size": self.chunk_size,
            "overlap": self.overlap,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class BatchJob(Base):
    """Batch evaluation job record."""

    __tablename__ = "batch_jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    total_files = Column(Integer, default=0, nullable=False)
    completed = Column(Integer, default=0, nullable=False)
    failed = Column(Integer, default=0, nullable=False)
    status = Column(String(20), default="pending", nullable=False)  # pending | running | completed | failed
    average_score = Column(Float, nullable=True)
    processing_time_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    evaluations = relationship("Evaluation", back_populates="batch_job", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "total_files": self.total_files,
            "completed": self.completed,
            "failed": self.failed,
            "status": self.status,
            "average_score": self.average_score,
            "processing_time_ms": self.processing_time_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class ActivityLog(Base):
    """Activity timeline entry for the dashboard."""

    __tablename__ = "activity_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), nullable=True)
    action = Column(String(50), nullable=False)  # evaluation | upload | batch | login | rag_reset
    summary = Column(String(500), nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "action": self.action,
            "summary": self.summary,
            "metadata": self.metadata_json,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ─────────────────────────────────────────────
# Exams (Phase 3)
# ─────────────────────────────────────────────

class Exam(Base):
    """An exam: a set of questions, each with its own answer key."""

    __tablename__ = "exams"

    id = Column(String(36), primary_key=True, default=_uuid)
    title = Column(String(200), nullable=False)
    subject = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    # Reference-document collection used when grading this exam's answers.
    collection = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    questions = relationship(
        "ExamQuestion", back_populates="exam", order_by="ExamQuestion.number",
        cascade="all, delete-orphan",
    )

    def to_dict(self, include_questions: bool = True) -> dict:
        data = {
            "id": self.id,
            "title": self.title,
            "subject": self.subject,
            "description": self.description,
            "collection": self.collection,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_questions:
            data["questions"] = [q.to_dict() for q in self.questions]
            data["total_marks"] = round(sum(q.max_marks for q in self.questions), 2)
        return data


class ExamQuestion(Base):
    """One question of an exam with its model answer, rubric and marks."""

    __tablename__ = "exam_questions"
    __table_args__ = (UniqueConstraint("exam_id", "number", name="uq_exam_question_number"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    exam_id = Column(String(36), ForeignKey("exams.id"), nullable=False, index=True)
    number = Column(Integer, nullable=False)  # matches "Q<number>" on answer sheets
    question = Column(Text, nullable=False)
    model_answer = Column(Text, nullable=False)
    rubric = Column(Text, nullable=True)
    max_marks = Column(Float, default=10.0, nullable=False)

    exam = relationship("Exam", back_populates="questions")

    @property
    def label(self) -> str:
        return f"Q{self.number}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "number": self.number,
            "label": self.label,
            "question": self.question,
            "model_answer": self.model_answer,
            "rubric": self.rubric,
            "max_marks": self.max_marks,
        }


class Student(Base):
    """A student whose answer sheets are graded."""

    __tablename__ = "students"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(150), nullable=False)
    roll_number = Column(String(50), nullable=True, unique=True, index=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "roll_number": self.roll_number}


class Submission(Base):
    """One student's answer sheet for one exam. Each answer is an Evaluation."""

    __tablename__ = "submissions"

    id = Column(String(36), primary_key=True, default=_uuid)
    exam_id = Column(String(36), ForeignKey("exams.id"), nullable=False, index=True)
    student_id = Column(String(36), ForeignKey("students.id"), nullable=False, index=True)
    source = Column(String(20), nullable=False, default="text")  # text | file
    filename = Column(String(500), nullable=True)
    ocr_json = Column(JSON, nullable=True)        # engine, provider, model, warnings
    raw_text = Column(Text, nullable=True)
    unmatched_json = Column(JSON, nullable=True)  # answer segments with no matching question
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)

    student = relationship("Student")
    exam = relationship("Exam")
    evaluations = relationship("Evaluation", foreign_keys="Evaluation.submission_id", lazy="selectin")



# ─────────────────────────────────────────────
# Background jobs (Phase 4)
# ─────────────────────────────────────────────

class Job(Base):
    """A long-running task (batch grading, a whole class of answer sheets)."""

    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    kind = Column(String(30), nullable=False)          # batch | dataset | exam_sheets
    label = Column(String(300), nullable=True)
    status = Column(String(20), nullable=False, default="queued", index=True)
    # queued → running → completed | failed | cancelled
    progress_done = Column(Integer, nullable=False, default=0)
    progress_total = Column(Integer, nullable=False, default=0)
    params_json = Column(JSON, nullable=True)
    result_json = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    cancel_requested = Column(Boolean, nullable=False, default=False)
    created_by = Column(String(36), nullable=True, index=True)
    worker_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    started_at = Column(DateTime, nullable=True)
    heartbeat_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    def to_dict(self, include_result: bool = True) -> dict:
        total = self.progress_total or 0
        data = {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "status": self.status,
            "progress": {
                "done": self.progress_done or 0,
                "total": total,
                "percent": round((self.progress_done or 0) / total * 100, 1) if total else 0.0,
            },
            "error": self.error,
            "cancel_requested": bool(self.cancel_requested),
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }
        if include_result:
            data["result"] = self.result_json
        return data


# ─────────────────────────────────────────────
# Question bank, assignments and attempts (placement-prep upgrade)
# ─────────────────────────────────────────────

class Question(Base):
    """A question in the teacher's bank, with its answer key and rubric."""

    __tablename__ = "questions"

    id = Column(String(36), primary_key=True, default=_uuid)
    created_by = Column(String(36), nullable=True, index=True)
    text = Column(Text, nullable=False)
    topic = Column(String(100), nullable=False, index=True)
    difficulty = Column(String(10), nullable=False, default="medium")
    max_marks = Column(Float, nullable=False, default=10.0)
    reference_answer = Column(Text, nullable=True)
    reference_is_ai = Column(Boolean, nullable=False, default=False)
    key_points = Column(JSON, nullable=True)        # list of strings
    weights = Column(JSON, nullable=True)           # rubric weights; None = defaults
    notes = Column(Text, nullable=True)             # marking guidance for the grader
    is_practice = Column(Boolean, nullable=False, default=False)  # students may practise it freely
    is_archived = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    def to_dict(self, include_answer_key: bool = True) -> dict:
        data = {
            "id": self.id,
            "text": self.text,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "max_marks": self.max_marks,
            "is_practice": bool(self.is_practice),
            "is_archived": bool(self.is_archived),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_answer_key:
            from app.rubric import DEFAULT_WEIGHTS

            data.update({
                "reference_answer": self.reference_answer,
                "reference_is_ai": bool(self.reference_is_ai),
                "key_points": list(self.key_points or []),
                "weights": self.weights or dict(DEFAULT_WEIGHTS),
                "custom_weights": self.weights is not None,
                "notes": self.notes,
                "created_by": self.created_by,
                "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            })
        return data


class Assignment(Base):
    """A set of questions a teacher publishes for students to answer."""

    __tablename__ = "assignments"

    id = Column(String(36), primary_key=True, default=_uuid)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(String(36), nullable=True, index=True)
    due_at = Column(DateTime, nullable=True)
    is_published = Column(Boolean, nullable=False, default=False, index=True)
    allow_resubmission = Column(Boolean, nullable=False, default=False)
    reveal_model_answer = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    published_at = Column(DateTime, nullable=True)

    items = relationship("AssignmentQuestion", back_populates="assignment",
                         order_by="AssignmentQuestion.position", cascade="all, delete-orphan")


class AssignmentQuestion(Base):
    __tablename__ = "assignment_questions"
    __table_args__ = (UniqueConstraint("assignment_id", "question_id", name="uq_assignment_question"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    assignment_id = Column(String(36), ForeignKey("assignments.id"), nullable=False, index=True)
    question_id = Column(String(36), ForeignKey("questions.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0)

    assignment = relationship("Assignment", back_populates="items")
    question = relationship("Question")


class Attempt(Base):
    """One student's answer to one question (in an assignment, or as practice)."""

    __tablename__ = "attempts"

    id = Column(String(36), primary_key=True, default=_uuid)
    student_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    question_id = Column(String(36), ForeignKey("questions.id"), nullable=False, index=True)
    assignment_id = Column(String(36), ForeignKey("assignments.id"), nullable=True, index=True)
    answer = Column(Text, nullable=False)
    answer_hash = Column(String(64), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False, default=1)
    evaluation_id = Column(String(36), ForeignKey("evaluations.id"), nullable=True, index=True)
    flags_json = Column(JSON, nullable=True)   # teacher-only details, e.g. a matching peer attempt
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)

    question = relationship("Question")
    evaluation = relationship("Evaluation")
    student = relationship("User")

