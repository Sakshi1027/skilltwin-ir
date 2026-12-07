"""
app/routers/timed_practice.py  —  Phase 12

Timed Practice API.

Endpoints:
  POST /api/timed-practice/start              → Create a timed practice session
  GET  /api/timed-practice/{session_id}        → Get session details, questions (no answers), & remaining time
  POST /api/timed-practice/{session_id}/responses → Submit answer, validate time, update Skill Twin
  POST /api/timed-practice/{session_id}/complete  → Manually finalize session
  GET  /api/timed-practice/history             → Get student's timed practice history
  GET  /api/timed-practice/{session_id}/report → Get detailed performance analytics report
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.question import QuestionPractice
from app.schemas.timed_practice import (
    TimedPracticeStartRequest,
    TimedPracticeResponseCreate,
    TimedPracticeResponseFeedback,
    TimedPracticeSessionRead,
    TimedPracticeHistoryItem,
    TimedPracticeReport,
)
from app.dependencies.dev_identity import resolve_dev_user_id
from app.services import timed_practice_service

router = APIRouter(prefix="/api/timed-practice", tags=["Timed Practice"])


@router.post("/start", response_model=TimedPracticeSessionRead, status_code=status.HTTP_201_CREATED)
def start_session(
    payload: TimedPracticeStartRequest,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Start a new timed practice session with server-enforced deadline.
    Question answers and explanations are omitted.
    """
    try:
        session, questions = timed_practice_service.start_timed_practice(
            db=db,
            user_id=user_id,
            duration_minutes=payload.duration_minutes,
            total_questions=payload.total_questions,
            skill_ids=payload.skill_ids,
            difficulty=payload.difficulty,
        )
        practice_questions = [QuestionPractice.model_validate(q) for q in questions]
        remaining = session.total_duration_seconds
        answered_count = len([k for k, v in (session.question_timing_data or {}).items() if v.get("is_answered")])

        return TimedPracticeSessionRead(
            id=session.id,
            user_id=session.user_id,
            assessment_session_id=session.assessment_session_id,
            total_duration_seconds=session.total_duration_seconds,
            started_at=session.started_at,
            expires_at=session.expires_at,
            submitted_at=session.submitted_at,
            actual_elapsed_seconds=session.actual_elapsed_seconds,
            remaining_seconds=remaining,
            status=session.status,
            total_questions=session.total_questions,
            answered_questions=answered_count,
            questions=practice_questions,
            question_timing_data=session.question_timing_data or {},
            difficulty=session.difficulty,
            skill_ids=session.skill_ids,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.get("/history", response_model=List[TimedPracticeHistoryItem])
def get_history(
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """List student's past timed practice sessions."""
    sessions = timed_practice_service.get_timed_practice_history(db, user_id)
    history = []
    for s in sessions:
        summary = s.analytics_summary or {}
        history.append(
            TimedPracticeHistoryItem(
                id=s.id,
                assessment_session_id=s.assessment_session_id,
                total_duration_seconds=s.total_duration_seconds,
                actual_elapsed_seconds=s.actual_elapsed_seconds,
                status=s.status,
                total_questions=s.total_questions,
                attempted_questions=summary.get("questions_attempted", 0),
                correct_count=summary.get("correct_count", 0),
                accuracy_percentage=summary.get("accuracy_percentage", 0.0),
                started_at=s.started_at,
                completed_at=s.submitted_at,
            )
        )
    return history


@router.get("/{session_id}", response_model=TimedPracticeSessionRead)
def get_session(
    session_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Retrieve session details, questions without answer keys, and current remaining time.
    Automatically checks deadline and finalizes if expired.
    """
    try:
        session, questions, responses, remaining = timed_practice_service.get_timed_practice_session(
            db=db,
            session_id=session_id,
            user_id=user_id,
        )
        practice_questions = [QuestionPractice.model_validate(q) for q in questions]
        answered_count = len([r for r in responses if r.is_answered])

        return TimedPracticeSessionRead(
            id=session.id,
            user_id=session.user_id,
            assessment_session_id=session.assessment_session_id,
            total_duration_seconds=session.total_duration_seconds,
            started_at=session.started_at,
            expires_at=session.expires_at,
            submitted_at=session.submitted_at,
            actual_elapsed_seconds=session.actual_elapsed_seconds,
            remaining_seconds=remaining,
            status=session.status,
            total_questions=session.total_questions,
            answered_questions=answered_count,
            questions=practice_questions,
            question_timing_data=session.question_timing_data or {},
            difficulty=session.difficulty,
            skill_ids=session.skill_ids,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.post("/{session_id}/responses", response_model=TimedPracticeResponseFeedback, status_code=status.HTTP_201_CREATED)
def submit_response(
    session_id: int,
    payload: TimedPracticeResponseCreate,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Submit and evaluate a student answer within the timed session.
    Server verifies deadline before accepting response.
    Updates Bayesian Skill Twin atomically for eligible answered questions.
    """
    try:
        response = timed_practice_service.submit_timed_response(
            db=db,
            session_id=session_id,
            user_id=user_id,
            question_id=payload.question_id,
            answer_text=payload.answer_text,
            time_spent_seconds=payload.time_spent_seconds,
            is_answered=payload.is_answered,
        )
        return TimedPracticeResponseFeedback(
            id=response.id,
            question_id=response.question_id,
            is_correct=response.is_correct,
            is_answered=response.is_answered,
            time_spent_seconds=response.response_time_seconds,
            submitted_at=response.submitted_at,
        )
    except ValueError as err:
        msg = str(err)
        if "Cannot submit response" in msg or "already been answered" in msg:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.post("/{session_id}/complete", response_model=TimedPracticeReport)
def complete_session(
    session_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Manually finalize an active timed practice session and retrieve analytics."""
    try:
        timed_practice_service.complete_timed_practice(db, session_id, user_id)
        return timed_practice_service.get_timed_practice_report(db, session_id, user_id)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))


@router.get("/{session_id}/report", response_model=TimedPracticeReport)
def get_report(
    session_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Retrieve detailed time-based performance analytics."""
    try:
        return timed_practice_service.get_timed_practice_report(db, session_id, user_id)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
