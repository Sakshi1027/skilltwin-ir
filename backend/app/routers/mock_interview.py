"""
app/routers/mock_interview.py  —  Phase 14

Mock Interview API:
  POST /api/mock-interviews/start                → Create & start an interview
  GET  /api/mock-interviews                      → List current student's interview history
  GET  /api/mock-interviews/{interview_id}       → Retrieve session state & public questions
  POST /api/mock-interviews/{interview_id}/answers  → Save & evaluate an answer
  POST /api/mock-interviews/{interview_id}/complete → Finalize an interview
  GET  /api/mock-interviews/{interview_id}/report   → Retrieve completed interview report
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Header, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.mock_interview import (
    MockInterviewStartRequest,
    MockInterviewAnswerRequest,
    MockInterviewSessionRead,
    MockInterviewHistoryItem,
    InterviewAnswerRead,
    MockInterviewReport,
)
from app.dependencies.dev_identity import resolve_dev_user_id
from app.services import mock_interview_service


router = APIRouter(prefix="/api/mock-interviews", tags=["Mock Interview"])


@router.post("/start", response_model=MockInterviewSessionRead, status_code=status.HTTP_201_CREATED)
def start_interview(
    payload: MockInterviewStartRequest,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        interview = mock_interview_service.start_mock_interview(
            db=db,
            user_id=user_id,
            role_id=payload.role_id,
            interview_type=payload.interview_type,
            difficulty=payload.difficulty,
            total_questions=payload.total_questions,
            duration_minutes=payload.duration_minutes,
        )
        interview, questions, remaining = mock_interview_service.get_mock_interview_session(
            db=db, interview_id=interview.id, user_id=user_id
        )
        return MockInterviewSessionRead(
            id=interview.id,
            user_id=interview.user_id,
            role_id=interview.role_id,
            role_name=(interview.config_metadata or {}).get("role_name"),
            interview_type=interview.interview_type,
            difficulty=interview.difficulty,
            total_questions=interview.total_questions,
            answered_count=sum(1 for q in questions if q.is_submitted),
            duration_minutes=interview.duration_minutes,
            started_at=interview.started_at,
            expires_at=interview.expires_at,
            completed_at=interview.completed_at,
            remaining_seconds=remaining,
            status=interview.status,
            overall_score=interview.overall_score,
            max_possible_score=interview.max_possible_score,
            questions=questions,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.get("", response_model=List[MockInterviewHistoryItem])
def list_interviews(
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    sessions = mock_interview_service.list_mock_interviews(db, user_id)
    items: List[MockInterviewHistoryItem] = []
    for s in sessions:
        summary = s.report_summary or {}
        answered_cnt = summary.get("answered_count")
        if answered_cnt is None:
            answered_cnt = len([a for a in s.answers if a.is_answered])
        items.append(
            MockInterviewHistoryItem(
                id=s.id,
                role_id=s.role_id,
                role_name=(s.config_metadata or {}).get("role_name"),
                interview_type=s.interview_type,
                difficulty=s.difficulty,
                total_questions=s.total_questions,
                answered_count=answered_cnt,
                duration_minutes=s.duration_minutes,
                status=s.status,
                overall_score=s.overall_score,
                max_possible_score=s.max_possible_score,
                started_at=s.started_at,
                completed_at=s.completed_at,
            )
        )
    return items


@router.get("/{interview_id}", response_model=MockInterviewSessionRead)
def get_interview(
    interview_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        interview, questions, remaining = mock_interview_service.get_mock_interview_session(
            db=db, interview_id=interview_id, user_id=user_id
        )
        return MockInterviewSessionRead(
            id=interview.id,
            user_id=interview.user_id,
            role_id=interview.role_id,
            role_name=(interview.config_metadata or {}).get("role_name"),
            interview_type=interview.interview_type,
            difficulty=interview.difficulty,
            total_questions=interview.total_questions,
            answered_count=sum(1 for q in questions if q.is_submitted),
            duration_minutes=interview.duration_minutes,
            started_at=interview.started_at,
            expires_at=interview.expires_at,
            completed_at=interview.completed_at,
            remaining_seconds=remaining,
            status=interview.status,
            overall_score=interview.overall_score,
            max_possible_score=interview.max_possible_score,
            questions=questions,
        )
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))


@router.post("/{interview_id}/answers", response_model=InterviewAnswerRead, status_code=status.HTTP_201_CREATED)
def submit_answer(
    interview_id: int,
    payload: MockInterviewAnswerRequest,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        ans = mock_interview_service.submit_interview_answer(
            db=db,
            interview_id=interview_id,
            user_id=user_id,
            interview_question_id=payload.interview_question_id,
            answer_text=payload.answer_text,
            is_answered=payload.is_answered,
        )
        return InterviewAnswerRead.model_validate(ans)
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.post("/{interview_id}/complete", response_model=MockInterviewReport)
def complete_interview(
    interview_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        mock_interview_service.complete_mock_interview(db, interview_id, user_id)
        return mock_interview_service.get_mock_interview_report(db, interview_id, user_id)
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.get("/{interview_id}/report", response_model=MockInterviewReport)
def get_report(
    interview_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        return mock_interview_service.get_mock_interview_report(db, interview_id, user_id)
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
