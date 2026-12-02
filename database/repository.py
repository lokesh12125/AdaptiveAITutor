"""
database/repository.py
----------------------
Data access layer providing type-safe CRUD operations for all models.
Every public method uses its own session via the context manager.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import func, desc

from database.models import Evaluation, Document, BatchJob, ActivityLog, User
from database.session import get_session


def _naive_utcnow() -> datetime:
    """UTC without tzinfo, stored as-is by SQLite and PostgreSQL alike."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def question_key(question: str) -> str:
    """Stable key for "the same question": case, spacing and punctuation ignored."""
    normalized = re.sub(r"[^a-z0-9 ]+", "", " ".join((question or "").lower().split()))
    return hashlib.sha1(normalized.strip().encode("utf-8")).hexdigest()


class Repository:
    """Centralized data-access object for ExplainGrade-AI."""

    # ─────────────────────────────────────────
    # Evaluations
    # ─────────────────────────────────────────

    @staticmethod
    def save_evaluation(data: dict) -> Evaluation:
        """Persist a new evaluation record."""
        with get_session() as session:
            evaluation = Evaluation(
                user_id=data.get("user_id"),
                batch_job_id=data.get("batch_job_id"),
                submission_id=data.get("submission_id"),
                exam_question_id=data.get("exam_question_id"),
                verdict=data.get("verdict"),
                topic=data.get("topic"),
                difficulty=data.get("difficulty"),
                max_marks=data.get("max_marks"),
                question=data.get("question", ""),
                question_key=question_key(data.get("question", "")),
                model_answer=data.get("model_answer", ""),
                student_answer=data.get("student_answer", ""),
                rubric=data.get("rubric"),
                collection=data.get("collection"),
                similarity_score=data.get("similarity_score"),
                llm_score=data.get("llm_score"),
                final_score=data.get("final_score"),
                confidence_score=data.get("confidence_score"),
                grade=data.get("grade"),
                concept_coverage=data.get("concept_coverage"),
                evaluation_method=data.get("evaluation_method"),
                processing_time_ms=data.get("processing_time_ms"),
                status=data.get("status", "completed"),
                needs_review=bool(data.get("needs_review", False)),
                review_status="pending" if data.get("needs_review") else None,
                integrity_json=data.get("integrity"),
                scores_json=data.get("scores"),
                feedback_json=data.get("feedback"),
                concepts_json=data.get("concepts"),
                pipeline_trace_json=data.get("pipeline_trace"),
                retrieved_references_json=data.get("retrieved_references"),
            )
            session.add(evaluation)
            session.flush()

            # Log activity
            Repository._log_activity(
                session,
                user_id=data.get("user_id"),
                action="evaluation",
                summary=f"Evaluated: {data.get('question', '')[:60]}... → {data.get('grade', 'N/A')} ({(data.get('final_score') or 0):.1f}/10)",
                metadata={"evaluation_id": evaluation.id, "grade": data.get("grade"), "score": data.get("final_score")},
            )
            return evaluation

    @staticmethod
    def get_evaluations(
        limit: int = 50,
        offset: int = 0,
        user_id: Optional[str] = None,
    ) -> list[Evaluation]:
        """Fetch recent evaluations, newest first."""
        with get_session() as session:
            query = session.query(Evaluation)
            if user_id:
                query = query.filter(Evaluation.user_id == user_id)
            results = query.order_by(desc(Evaluation.created_at)).offset(offset).limit(limit).all()
            # Detach from session
            session.expunge_all()
            return results

    @staticmethod
    def get_evaluation_by_id(evaluation_id: str) -> Optional[Evaluation]:
        """Fetch a single evaluation by ID."""
        with get_session() as session:
            result = session.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
            if result:
                session.expunge(result)
            return result

    # ─────────────────────────────────────────
    # Teacher review
    # ─────────────────────────────────────────

    @staticmethod
    def get_review_queue(limit: int = 20, offset: int = 0) -> list[Evaluation]:
        """Flagged evaluations a teacher has not reviewed yet, oldest first."""
        with get_session() as session:
            results = (
                session.query(Evaluation)
                .filter(Evaluation.needs_review.is_(True))
                .filter((Evaluation.review_status.is_(None)) | (Evaluation.review_status == "pending"))
                .order_by(Evaluation.created_at)
                .offset(offset)
                .limit(limit)
                .all()
            )
            session.expunge_all()
            return results

    @staticmethod
    def count_review_queue() -> int:
        with get_session() as session:
            return (
                session.query(func.count(Evaluation.id))
                .filter(Evaluation.needs_review.is_(True))
                .filter((Evaluation.review_status.is_(None)) | (Evaluation.review_status == "pending"))
                .scalar() or 0
            )

    @staticmethod
    def submit_review(
        evaluation_id: str,
        teacher_score: Optional[float],
        feedback: Optional[str] = None,
        reviewer: Optional[str] = None,
    ) -> Optional[Evaluation]:
        """
        Record a teacher's decision. teacher_score=None approves the AI score.
        The evaluation leaves the review queue either way.
        """
        with get_session() as session:
            evaluation = session.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
            if evaluation is None:
                return None
            approved = teacher_score is None
            evaluation.teacher_score = (
                evaluation.final_score if approved else round(float(teacher_score), 2)
            )
            evaluation.review_status = "approved" if approved else "overridden"
            evaluation.teacher_feedback = (feedback or "").strip() or None
            evaluation.reviewed_by = (reviewer or "").strip() or None
            evaluation.reviewed_at = datetime.now(timezone.utc)
            evaluation.needs_review = False
            Repository._log_activity(
                session,
                action="review",
                summary=(
                    f"Teacher {'approved' if approved else 'changed'} score for: "
                    f"{(evaluation.question or '')[:50]}… → {evaluation.teacher_score:.1f}/10"
                ),
                metadata={"evaluation_id": evaluation.id, "status": evaluation.review_status},
            )
            session.flush()
            session.expunge(evaluation)
            return evaluation

    @staticmethod
    def get_teacher_examples(question: str, limit: int = 3) -> list[dict]:
        """Teacher-reviewed answers to the same question, newest first."""
        with get_session() as session:
            rows = (
                session.query(Evaluation)
                .filter(Evaluation.question_key == question_key(question))
                .filter(Evaluation.teacher_score.isnot(None))
                .order_by(desc(Evaluation.reviewed_at))
                .limit(limit)
                .all()
            )
            return [
                {
                    "evaluation_id": e.id,
                    "student_answer": e.student_answer,
                    "teacher_score": e.teacher_score,
                    "teacher_feedback": e.teacher_feedback,
                    "ai_score": e.final_score,
                }
                for e in rows
            ]

    @staticmethod
    def get_reviewed_rows() -> list[dict]:
        """Training rows for calibration from teacher-reviewed evaluations."""
        with get_session() as session:
            rows = session.query(Evaluation).filter(Evaluation.teacher_score.isnot(None)).all()
            result = []
            for e in rows:
                scores = e.scores_json or {}
                result.append({
                    "raw_cosine": scores.get("raw_cosine_similarity"),
                    "similarity_score": e.similarity_score,
                    "llm_score": e.llm_score,
                    "method": e.evaluation_method,
                    "truth": e.teacher_score,
                })
            return result

    @staticmethod
    def search_evaluations(query: str, limit: int = 20) -> list[Evaluation]:
        """Search evaluations by question or student answer content."""
        with get_session() as session:
            search_term = f"%{query}%"
            results = (
                session.query(Evaluation)
                .filter(
                    # ilike: case-insensitive on PostgreSQL too (SQLite's LIKE already is).
                    (Evaluation.question.ilike(search_term))
                    | (Evaluation.student_answer.ilike(search_term))
                )
                .order_by(desc(Evaluation.created_at))
                .limit(limit)
                .all()
            )
            session.expunge_all()
            return results

    # ─────────────────────────────────────────
    # Dashboard Analytics
    # ─────────────────────────────────────────

    @staticmethod
    def get_dashboard_stats() -> dict:
        """Aggregate statistics for the dashboard KPI cards."""
        with get_session() as session:
            total = session.query(func.count(Evaluation.id)).scalar() or 0
            avg_score = session.query(func.avg(Evaluation.final_score)).scalar()
            avg_similarity = session.query(func.avg(Evaluation.similarity_score)).scalar()
            avg_confidence = session.query(func.avg(Evaluation.confidence_score)).scalar()
            avg_time = session.query(func.avg(Evaluation.processing_time_ms)).scalar()

            # Today's count
            today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            today_count = (
                session.query(func.count(Evaluation.id))
                .filter(Evaluation.created_at >= today_start)
                .scalar() or 0
            )

            # This week's count
            week_start = today_start - timedelta(days=today_start.weekday())
            week_count = (
                session.query(func.count(Evaluation.id))
                .filter(Evaluation.created_at >= week_start)
                .scalar() or 0
            )

            needs_review_count = (
                session.query(func.count(Evaluation.id))
                .filter(Evaluation.needs_review.is_(True))
                .scalar() or 0
            )

            reviewed = (
                session.query(Evaluation.final_score, Evaluation.teacher_score)
                .filter(Evaluation.teacher_score.isnot(None))
                .all()
            )
            ai_teacher_mae = (
                round(sum(abs((f or 0) - t) for f, t in reviewed) / len(reviewed), 2)
                if reviewed else None
            )
            overridden = (
                session.query(func.count(Evaluation.id))
                .filter(Evaluation.review_status == "overridden")
                .scalar() or 0
            )

            # Grade distribution
            grades = session.query(Evaluation.grade, func.count(Evaluation.id)).group_by(Evaluation.grade).all()
            grade_distribution = {grade: count for grade, count in grades if grade}

            # Documents indexed
            doc_count = session.query(func.count(Document.id)).scalar() or 0
            total_chunks = session.query(func.sum(Document.chunk_count)).scalar() or 0

            # Most missed concepts (aggregate from JSON)
            # We'll compute this from recent evaluations
            recent_evals = (
                session.query(Evaluation.feedback_json)
                .filter(Evaluation.feedback_json.isnot(None))
                .order_by(desc(Evaluation.created_at))
                .limit(50)
                .all()
            )
            missed_concepts: dict[str, int] = {}
            for (feedback_json,) in recent_evals:
                if feedback_json and isinstance(feedback_json, dict):
                    for concept in feedback_json.get("missing_concepts", []):
                        if isinstance(concept, str) and concept.strip():
                            key = concept.strip().lower()
                            missed_concepts[key] = missed_concepts.get(key, 0) + 1

            top_missed = sorted(missed_concepts.items(), key=lambda x: x[1], reverse=True)[:5]

            # Score distribution for chart
            score_ranges = {
                "0-2": 0, "2-4": 0, "4-6": 0, "6-8": 0, "8-10": 0,
            }
            scores_list = session.query(Evaluation.final_score).filter(Evaluation.final_score.isnot(None)).all()
            for (score,) in scores_list:
                if score is not None:
                    if score < 2:
                        score_ranges["0-2"] += 1
                    elif score < 4:
                        score_ranges["2-4"] += 1
                    elif score < 6:
                        score_ranges["4-6"] += 1
                    elif score < 8:
                        score_ranges["6-8"] += 1
                    else:
                        score_ranges["8-10"] += 1

            # Weekly trend (last 7 days)
            weekly_trend = []
            for days_ago in range(6, -1, -1):
                day = today_start - timedelta(days=days_ago)
                next_day = day + timedelta(days=1)
                day_count = (
                    session.query(func.count(Evaluation.id))
                    .filter(Evaluation.created_at >= day, Evaluation.created_at < next_day)
                    .scalar() or 0
                )
                day_avg = (
                    session.query(func.avg(Evaluation.final_score))
                    .filter(Evaluation.created_at >= day, Evaluation.created_at < next_day)
                    .scalar()
                )
                weekly_trend.append({
                    "date": day.strftime("%a %b %d"),
                    "count": day_count,
                    "avg_score": round(float(day_avg), 2) if day_avg else None,
                })

            return {
                "total_evaluations": total,
                "average_score": round(float(avg_score), 2) if avg_score else 0.0,
                "average_similarity": round(float(avg_similarity), 2) if avg_similarity else 0.0,
                "average_confidence": round(float(avg_confidence), 2) if avg_confidence else 0.0,
                "average_processing_time_ms": round(float(avg_time), 1) if avg_time else 0.0,
                "today_evaluations": today_count,
                "week_evaluations": week_count,
                "needs_review_count": needs_review_count,
                "reviewed_count": len(reviewed),
                "overridden_count": overridden,
                "ai_teacher_mae": ai_teacher_mae,
                "documents_indexed": doc_count,
                "total_chunks": total_chunks,
                "grade_distribution": grade_distribution,
                "score_distribution": score_ranges,
                "top_missed_concepts": [{"concept": c, "count": n} for c, n in top_missed],
                "weekly_trend": weekly_trend,
            }

    # ─────────────────────────────────────────
    # Documents
    # ─────────────────────────────────────────

    @staticmethod
    def save_document(data: dict) -> Document:
        """Record an indexed teacher document."""
        with get_session() as session:
            doc = Document(
                id=data.get("document_id"),
                filename=data.get("filename", "unknown"),
                collection=data.get("collection"),
                source=data.get("source"),
                file_type=data.get("file_type"),
                file_size_bytes=data.get("file_size_bytes"),
                chunk_count=data.get("chunks_added", 0),
                characters_extracted=data.get("characters_extracted", 0),
                chunk_size=data.get("chunk_size"),
                overlap=data.get("overlap"),
            )
            session.add(doc)
            session.flush()

            Repository._log_activity(
                session,
                action="upload",
                summary=f"Indexed document: {data.get('filename', 'unknown')} → {data.get('collection') or 'default'} ({data.get('chunks_added', 0)} chunks)",
                metadata={"document_id": doc.id, "collection": data.get("collection")},
            )
            return doc

    @staticmethod
    def get_documents(limit: int = 50, collection: Optional[str] = None) -> list[Document]:
        """Fetch indexed documents, optionally for one collection."""
        with get_session() as session:
            query = session.query(Document)
            if collection:
                query = query.filter(Document.collection == collection)
            results = query.order_by(desc(Document.created_at)).limit(limit).all()
            session.expunge_all()
            return results

    @staticmethod
    def get_document(document_id: str) -> Optional[Document]:
        with get_session() as session:
            doc = session.query(Document).filter(Document.id == document_id).first()
            if doc:
                session.expunge(doc)
            return doc

    @staticmethod
    def delete_document(document_id: str) -> bool:
        """Remove a document record."""
        with get_session() as session:
            doc = session.query(Document).filter(Document.id == document_id).first()
            if doc:
                Repository._log_activity(
                    session,
                    action="document_delete",
                    summary=f"Removed document: {doc.filename}",
                    metadata={"document_id": doc.id, "collection": doc.collection},
                )
                session.delete(doc)
                return True
            return False

    @staticmethod
    def delete_documents_in_collection(collection: str, include_unassigned: bool = False) -> int:
        """Remove all document records of a collection. Returns how many were removed."""
        with get_session() as session:
            condition = Document.collection == collection
            if include_unassigned:
                condition = condition | Document.collection.is_(None)
            removed = session.query(Document).filter(condition).delete(synchronize_session=False)
            return int(removed or 0)

    # ─────────────────────────────────────────
    # Batch Jobs
    # ─────────────────────────────────────────

    @staticmethod
    def create_batch_job(total_files: int, user_id: Optional[str] = None) -> BatchJob:
        """Create a new batch job record."""
        with get_session() as session:
            job = BatchJob(total_files=total_files, user_id=user_id, status="running")
            session.add(job)
            session.flush()
            session.expunge(job)
            return job

    @staticmethod
    def update_batch_job(job_id: str, **kwargs) -> None:
        """Update batch job fields."""
        with get_session() as session:
            job = session.query(BatchJob).filter(BatchJob.id == job_id).first()
            if job:
                for key, value in kwargs.items():
                    if hasattr(job, key):
                        setattr(job, key, value)

    @staticmethod
    def get_batch_jobs(limit: int = 20) -> list[BatchJob]:
        """Fetch recent batch jobs."""
        with get_session() as session:
            results = session.query(BatchJob).order_by(desc(BatchJob.created_at)).limit(limit).all()
            session.expunge_all()
            return results

    # ─────────────────────────────────────────
    # Activity Log
    # ─────────────────────────────────────────

    @staticmethod
    def _log_activity(
        session,
        action: str,
        summary: str = "",
        user_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """Internal: log an activity entry within an existing session."""
        entry = ActivityLog(
            user_id=user_id,
            action=action,
            summary=summary,
            metadata_json=metadata,
        )
        session.add(entry)

    @staticmethod
    def log_activity(
        action: str,
        summary: str = "",
        user_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """Public: log an activity entry with its own session."""
        with get_session() as session:
            Repository._log_activity(session, action=action, summary=summary, user_id=user_id, metadata=metadata)

    @staticmethod
    def get_recent_activity(limit: int = 20) -> list[ActivityLog]:
        """Fetch the most recent activity entries."""
        with get_session() as session:
            results = (
                session.query(ActivityLog)
                .order_by(desc(ActivityLog.created_at))
                .limit(limit)
                .all()
            )
            session.expunge_all()
            return results

    # ─────────────────────────────────────────
    # Users / Auth
    # ─────────────────────────────────────────

    @staticmethod
    def get_user_by_username(username: str) -> Optional[User]:
        """Lookup user by username."""
        with get_session() as session:
            user = session.query(User).filter(User.username == username).first()
            if user:
                session.expunge(user)
            return user

    @staticmethod
    def get_user_by_id(user_id: str) -> Optional[User]:
        with get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                session.expunge(user)
            return user

    @staticmethod
    def create_user(username: str, password_hash: str, display_name: str, role: str,
                    email: Optional[str] = None) -> User:
        with get_session() as session:
            user = User(username=username, password_hash=password_hash, display_name=display_name,
                        role=role, email=email, password_changed_at=_naive_utcnow())
            session.add(user)
            session.flush()
            session.expunge(user)
            return user

    @staticmethod
    def update_user(user_id: str, **fields) -> Optional[User]:
        """Update role / is_active / display_name / email / password_hash."""
        with get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()
            if user is None:
                return None
            for key in ("role", "is_active", "display_name", "email"):
                if fields.get(key) is not None:
                    setattr(user, key, fields[key])
            if fields.get("password_hash"):
                user.password_hash = fields["password_hash"]
                user.password_changed_at = _naive_utcnow()
            session.flush()
            session.expunge(user)
            return user

    @staticmethod
    def record_login(user_id: str) -> None:
        with get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                user.last_login_at = datetime.now(timezone.utc)
                Repository._log_activity(session, action="login", user_id=user_id,
                                         summary=f"{user.display_name} signed in")

    @staticmethod
    def count_users() -> int:
        with get_session() as session:
            return session.query(func.count(User.id)).scalar() or 0

    @staticmethod
    def get_all_users() -> list[User]:
        """Fetch all users."""
        with get_session() as session:
            results = session.query(User).order_by(User.created_at).all()
            session.expunge_all()
            return results

    @staticmethod
    def verify_password(stored_hash: str, password: str) -> bool:
        """Verify a password against its stored hash."""
        try:
            import bcrypt
            return bcrypt.checkpw(password.encode(), stored_hash.encode())
        except ImportError:
            import hashlib
            return stored_hash == hashlib.sha256(password.encode()).hexdigest()
