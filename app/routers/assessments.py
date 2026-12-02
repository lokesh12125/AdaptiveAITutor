"""
app/routers/assessments.py
--------------------------
Question bank, assignments, student attempts, practice, progress.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app import assessments as svc
from app.auth import Principal, require_student, require_teacher

router = APIRouter(tags=["Assessments"])

Difficulty = Literal["easy", "medium", "hard"]
ProviderName = Literal["gemini", "openai", "anthropic"]


class QuestionIn(BaseModel):
    text: str = Field(..., min_length=10, max_length=4000)
    topic: str = Field(..., min_length=1, max_length=100)
    difficulty: Difficulty = "medium"
    max_marks: float = Field(10.0, gt=0, le=1000)
    reference_answer: Optional[str] = Field(None, max_length=20000)
    reference_is_ai: bool = False
    key_points: List[str] = Field(default_factory=list, max_length=20)
    weights: Optional[Dict[str, float]] = None
    notes: Optional[str] = Field(None, max_length=8000)
    is_practice: bool = False


class QuestionPatch(BaseModel):
    text: Optional[str] = Field(None, min_length=10, max_length=4000)
    topic: Optional[str] = Field(None, min_length=1, max_length=100)
    difficulty: Optional[Difficulty] = None
    max_marks: Optional[float] = Field(None, gt=0, le=1000)
    reference_answer: Optional[str] = Field(None, max_length=20000)
    reference_is_ai: Optional[bool] = None
    key_points: Optional[List[str]] = Field(None, max_length=20)
    weights: Optional[Dict[str, float]] = None
    notes: Optional[str] = Field(None, max_length=8000)
    is_practice: Optional[bool] = None
    is_archived: Optional[bool] = None


class DraftRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=4000)
    topic: Optional[str] = None
    difficulty: Optional[Difficulty] = None


class AssignmentIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    question_ids: List[str] = Field(..., min_length=1, max_length=50)
    due_at: Optional[str] = None
    allow_resubmission: bool = False
    reveal_model_answer: bool = True
    publish: bool = False


class AssignmentPatch(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    due_at: Optional[str] = None
    allow_resubmission: Optional[bool] = None
    reveal_model_answer: Optional[bool] = None
    published: Optional[bool] = None


class AnswerIn(BaseModel):
    answer: str = Field(..., max_length=20000)
    provider: Optional[ProviderName] = None


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except svc.Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except svc.AssessmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except svc.EvaluationUnavailable as exc:
        status = 503 if exc.error_type == "llm_not_configured" else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc


def _owner(principal: Principal) -> Optional[str]:
    return None if principal.anonymous else principal.id


# ── Question bank (teachers) ─────────────────

@router.get("/api/topics")
def list_topics(_: Principal = Depends(require_student)):
    return {"topics": svc.topics()}


@router.get("/api/questions", dependencies=[Depends(require_teacher)])
def list_questions(topic: Optional[str] = None, difficulty: Optional[Difficulty] = None,
                   q: Optional[str] = Query(None, max_length=200), include_archived: bool = False):
    items = svc.list_questions(topic=topic, difficulty=difficulty, search=q, include_archived=include_archived)
    return {"count": len(items), "questions": items}


@router.post("/api/questions")
def create_question(payload: QuestionIn, principal: Principal = Depends(require_teacher)):
    return _call(svc.create_question, payload.model_dump(), _owner(principal))


@router.post("/api/questions/draft-reference", dependencies=[Depends(require_teacher)])
def draft_reference(payload: DraftRequest):
    """AI-draft a model answer and key points for a question (teacher edits before saving)."""
    from app.rubric_generator import DraftUnavailable, draft_reference_answer

    try:
        return draft_reference_answer(payload.text, payload.topic, payload.difficulty)
    except DraftUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/questions/{question_id}", dependencies=[Depends(require_teacher)])
def get_question(question_id: str):
    question = svc.get_question(question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return question.to_dict()


@router.patch("/api/questions/{question_id}", dependencies=[Depends(require_teacher)])
def update_question(question_id: str, payload: QuestionPatch):
    updated = _call(svc.update_question, question_id, payload.model_dump(exclude_unset=True))
    if updated is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return updated


@router.delete("/api/questions/{question_id}", dependencies=[Depends(require_teacher)])
def archive_question(question_id: str):
    """Archive (questions with answers are kept for history)."""
    updated = svc.update_question(question_id, {"is_archived": True})
    if updated is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return {"archived": question_id}


# ── Assignments (teachers) ───────────────────

@router.get("/api/assignments", dependencies=[Depends(require_teacher)])
def list_assignments():
    items = svc.list_assignments()
    return {"count": len(items), "assignments": items}


@router.post("/api/assignments")
def create_assignment(payload: AssignmentIn, principal: Principal = Depends(require_teacher)):
    return _call(svc.create_assignment, payload.model_dump(), _owner(principal))


@router.get("/api/assignments/{assignment_id}", dependencies=[Depends(require_teacher)])
def get_assignment(assignment_id: str):
    data = svc.assignment_detail(assignment_id, teacher=True)
    if data is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return data


@router.patch("/api/assignments/{assignment_id}", dependencies=[Depends(require_teacher)])
def update_assignment(assignment_id: str, payload: AssignmentPatch):
    data = _call(svc.update_assignment, assignment_id, payload.model_dump(exclude_unset=True))
    if data is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return data


@router.delete("/api/assignments/{assignment_id}", dependencies=[Depends(require_teacher)])
def delete_assignment(assignment_id: str):
    if not _call(svc.delete_assignment, assignment_id):
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return {"deleted": assignment_id}


@router.get("/api/assignments/{assignment_id}/submissions", dependencies=[Depends(require_teacher)])
def assignment_submissions(assignment_id: str):
    data = svc.assignment_submissions(assignment_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return data


@router.get("/api/assignments/{assignment_id}/gradebook.csv", dependencies=[Depends(require_teacher)])
def assignment_gradebook(assignment_id: str):
    """Download the assignment's marks (latest answer per student and question) as CSV."""
    from fastapi.responses import Response

    csv_text = svc.assignment_gradebook_csv(assignment_id)
    if csv_text is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return Response(csv_text, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="assignment-gradebook.csv"'})


@router.get("/api/teacher/overview", dependencies=[Depends(require_teacher)])
def teacher_overview():
    return svc.teacher_overview()


# ── Students ─────────────────────────────────

@router.get("/api/student/assignments")
def my_assignments(principal: Principal = Depends(require_student)):
    items = svc.list_assignments(published_only=True, student_id=principal.id)
    return {"count": len(items), "assignments": items}


@router.get("/api/student/assignments/{assignment_id}")
def my_assignment(assignment_id: str, principal: Principal = Depends(require_student)):
    data = svc.assignment_detail(assignment_id, teacher=False, student_id=principal.id)
    if data is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return data


@router.post("/api/student/assignments/{assignment_id}/questions/{question_id}/attempts")
def answer_assignment_question(assignment_id: str, question_id: str, payload: AnswerIn,
                               principal: Principal = Depends(require_student)):
    """Submit an answer; it is evaluated immediately on the rubric."""
    from app.ratelimit import check_evaluation_quota

    check_evaluation_quota(principal)
    return _call(svc.submit_attempt, principal, question_id, payload.answer, assignment_id, payload.provider)


@router.get("/api/practice/questions")
def practice_questions(topic: Optional[str] = None, difficulty: Optional[Difficulty] = None,
                       _: Principal = Depends(require_student)):
    items = svc.list_questions(topic=topic, difficulty=difficulty, practice_only=True, include_answer_key=False)
    return {"count": len(items), "questions": items}


@router.post("/api/practice/questions/{question_id}/attempts")
def answer_practice_question(question_id: str, payload: AnswerIn, principal: Principal = Depends(require_student)):
    from app.ratelimit import check_evaluation_quota

    check_evaluation_quota(principal)
    return _call(svc.submit_attempt, principal, question_id, payload.answer, None, payload.provider)


@router.get("/api/attempts")
def list_attempts(student_id: Optional[str] = None, question_id: Optional[str] = None,
                  assignment_id: Optional[str] = None, limit: int = Query(50, ge=1, le=200),
                  principal: Principal = Depends(require_student)):
    items = svc.list_attempts(principal, student_id=student_id, question_id=question_id,
                              assignment_id=assignment_id, limit=limit)
    return {"count": len(items), "attempts": items}


@router.get("/api/attempts/{attempt_id}")
def get_attempt(attempt_id: str, principal: Principal = Depends(require_student)):
    data = svc.attempt_detail(attempt_id, viewer=principal)
    if data is None:
        raise HTTPException(status_code=404, detail="Attempt not found.")
    return data


@router.get("/api/student/progress")
def my_progress(principal: Principal = Depends(require_student)):
    if principal.anonymous:
        raise HTTPException(status_code=400, detail="Sign in as a student to see progress.")
    return svc.student_progress(principal.id)
