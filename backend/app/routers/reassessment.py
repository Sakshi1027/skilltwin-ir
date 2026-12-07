"""
app/routers/reassessment.py  —  Phase 11

Reassessment & Progress Tracking API.

Endpoints:
  POST /api/reassessment/plans/{plan_id}/start      → Start a post-remediation reassessment session
  GET  /api/reassessment/{reassessment_id}          → Get reassessment details and questions (without answers!)
  POST /api/reassessment/{reassessment_id}/responses→ Submit a response and update Skill Twin
  POST /api/reassessment/{reassessment_id}/complete → Complete reassessment and generate comparison report
  GET  /api/reassessment/history                    → Get student's reassessment history
  GET  /api/reassessment/{reassessment_id}/report   → Get detailed Before-and-After comparison report
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.response import Response
from app.schemas.question import QuestionPractice
from app.schemas.reassessment import (
    ReassessmentStartRequest,
    ReassessmentResponseCreate,
    ReassessmentResponseFeedback,
    ReassessmentAttemptRead,
    ReassessmentComparisonReport,
    ReassessmentHistoryItem,
)
from app.dependencies.dev_identity import resolve_dev_user_id
from app.services import reassessment_service

router = APIRouter(prefix="/api/reassessment", tags=["Reassessment"])


# ---------------------------------------------------------------------------
# Reassessment Endpoints
# ---------------------------------------------------------------------------

@router.post("/plans/{plan_id}/start", response_model=ReassessmentAttemptRead, status_code=status.HTTP_201_CREATED)
def start_reassessment(
    plan_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    target_question_count: int = Query(10, ge=3, le=25),
    db: Session = Depends(get_db),
):
    """
    Generate a new post-remediation reassessment attempt.
    Selects balanced questions targeting skills in the remediation plan,
    creates an immutable pre-remediation baseline snapshot, and returns questions
    with answers omitted.
    """
    try:
        attempt, questions = reassessment_service.start_reassessment(
            db=db,
            plan_id=plan_id,
            user_id=user_id,
            target_question_count=target_question_count,
        )
        return _attempt_to_read(db, attempt, questions)
    except ValueError as err:
        if "already answered" in str(err).lower():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.get("/history", response_model=List[ReassessmentHistoryItem])
def get_history(
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Retrieve all reassessment attempts for the current student."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User {user_id} not found")

    attempts = reassessment_service.get_reassessment_history(db, user_id)
    result = []
    for att in attempts:
        target_skill = att.target_skill
        # Count total questions from assessment session
        q_count = (
            db.query(Response)
            .filter(Response.assessment_session_id == att.assessment_session_id)
            .count()
        )
        result.append(
            ReassessmentHistoryItem(
                id=att.id,
                remediation_plan_id=att.remediation_plan_id,
                assessment_session_id=att.assessment_session_id,
                target_skill_id=att.target_skill_id,
                target_skill_name=target_skill.name if target_skill else f"Skill {att.target_skill_id}",
                attempt_number=att.attempt_number,
                status=att.status,
                overall_comparison_status=att.overall_comparison_status,
                total_questions=q_count,
                created_at=att.created_at,
                completed_at=att.completed_at,
            )
        )
    return result


@router.get("/{reassessment_id}", response_model=ReassessmentAttemptRead)
def get_reassessment(
    reassessment_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Retrieve reassessment details and question bank items.
    Answers and explanations are strictly omitted before submission.
    """
    try:
        attempt, questions, _ = reassessment_service.get_reassessment(db, reassessment_id, user_id)
        return _attempt_to_read(db, attempt, questions)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.post("/{reassessment_id}/responses", response_model=ReassessmentResponseFeedback, status_code=status.HTTP_201_CREATED)
def submit_response(
    reassessment_id: int,
    payload: ReassessmentResponseCreate,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Submit and evaluate a student answer for a reassessment question.
    Updates the Bayesian Skill Twin atomically for eligible answered questions.
    Idempotent: duplicate submissions return the existing evaluated response.
    """
    try:
        response = reassessment_service.submit_reassessment_response(
            db=db,
            reassessment_id=reassessment_id,
            user_id=user_id,
            question_id=payload.question_id,
            answer_text=payload.answer_text,
            response_time_seconds=payload.response_time_seconds,
            is_answered=payload.is_answered,
        )
        return ReassessmentResponseFeedback(
            id=response.id,
            question_id=response.question_id,
            is_correct=response.is_correct,
            is_answered=response.is_answered,
            response_time_seconds=response.response_time_seconds,
            submitted_at=response.submitted_at,
        )
    except ValueError as err:
        if "already answered" in str(err).lower():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.post("/{reassessment_id}/complete", response_model=ReassessmentComparisonReport)
def complete_reassessment(
    reassessment_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Complete the reassessment session, close question attempts, and compute
    the before-and-after Skill Twin comparison report.
    """
    try:
        attempt = reassessment_service.complete_reassessment(db, reassessment_id, user_id)
        return reassessment_service.get_comparison_report(db, attempt.id, user_id)
    except ValueError as err:
        if "already answered" in str(err).lower():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.get("/{reassessment_id}/report", response_model=ReassessmentComparisonReport)
def get_report(
    reassessment_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Retrieve before-and-after comparison report for a completed reassessment."""
    try:
        return reassessment_service.get_comparison_report(db, reassessment_id, user_id)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _attempt_to_read(db: Session, attempt, questions) -> ReassessmentAttemptRead:
    target_skill = attempt.target_skill
    practice_qs = [QuestionPractice.model_validate(q) for q in questions]

    # Count answered responses
    answered_count = (
        db.query(Response)
        .filter(
            Response.assessment_session_id == attempt.assessment_session_id,
            Response.is_answered == True,
        )
        .count()
    )

    return ReassessmentAttemptRead(
        id=attempt.id,
        user_id=attempt.user_id,
        remediation_plan_id=attempt.remediation_plan_id,
        assessment_session_id=attempt.assessment_session_id,
        target_skill_id=attempt.target_skill_id,
        target_skill_name=target_skill.name if target_skill else f"Skill {attempt.target_skill_id}",
        attempt_number=attempt.attempt_number,
        status=attempt.status,
        overall_comparison_status=attempt.overall_comparison_status,
        created_at=attempt.created_at,
        completed_at=attempt.completed_at,
        questions=practice_qs,
        total_questions=len(practice_qs),
        answered_questions=answered_count,
        baseline_snapshot=attempt.baseline_snapshot,
        results_summary=attempt.results_summary,
    )
