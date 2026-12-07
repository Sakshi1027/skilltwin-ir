"""
app/routers/assessments.py

Assessment session and response API router for SkillTwin-IR Phase 5.

Endpoints:
  POST   /assessments                                → create practice session
  GET    /assessments/{id}                           → get session
  PATCH  /assessments/{id}/complete                  → mark session complete
  POST   /assessments/{id}/responses                 → store a response
  GET    /assessments/{id}/responses                 → list responses for session
  GET    /users/{user_id}/assessments                → list user's sessions
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.schemas.assessment import (
    AssessmentSessionRead,
    AssessmentSessionCreate,
    AssessmentSessionComplete,
    DiagnosticStartRequest,
    DiagnosticStartResponse,
    DiagnosticResultSummary
)
from app.schemas.question import QuestionPractice
from app.schemas.response import ResponseRead, ResponseCreate
from app.services import assessment_service

router = APIRouter()


# ---------------------------------------------------------------------------
# Practice sessions
# ---------------------------------------------------------------------------

@router.post("/assessments", response_model=AssessmentSessionRead, status_code=201)
def create_assessment(
    assessment: AssessmentSessionCreate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """Start a new practice session."""
    assert_same_user(caller_id, assessment.user_id)
    try:
        return assessment_service.create_assessment(db=db, assessment=assessment)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/assessments/{assessment_id}", response_model=AssessmentSessionRead)
def read_assessment(
    assessment_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    session = assessment_service.get_assessment(db, assessment_id=assessment_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assessment session not found")
    assert_same_user(caller_id, session.user_id)
    return session


@router.patch("/assessments/{assessment_id}/complete", response_model=AssessmentSessionRead)
def complete_assessment(
    assessment_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Mark a practice session as completed.
    Sets status = 'completed' and stamps completed_at.
    """
    session = assessment_service.get_assessment(db, assessment_id=assessment_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assessment session not found")
    assert_same_user(caller_id, session.user_id)
    if session.status == "completed":
        raise HTTPException(status_code=400, detail="Assessment is already completed")
    
    session = assessment_service.complete_assessment(db, assessment_id=assessment_id)
    return session

# ---------------------------------------------------------------------------
# Diagnostic Sessions
# ---------------------------------------------------------------------------

@router.post("/assessments/diagnostic/start", response_model=DiagnosticStartResponse, status_code=201)
def start_diagnostic(
    request: DiagnosticStartRequest,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """Start a new diagnostic assessment."""
    assert_same_user(caller_id, request.user_id)
    try:
        session, questions = assessment_service.start_diagnostic_assessment(db, user_id=request.user_id)
        
        # Convert Questions to QuestionPractice
        practice_questions = [QuestionPractice.model_validate(q) for q in questions]
        
        return DiagnosticStartResponse(
            assessment_session=AssessmentSessionRead.model_validate(session),
            questions=practice_questions,
            total_questions=len(practice_questions)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/assessments/{assessment_id}/diagnostic/results", response_model=DiagnosticResultSummary)
def get_diagnostic_results(
    assessment_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    session = assessment_service.get_assessment(db, assessment_id=assessment_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assessment session not found")
    assert_same_user(caller_id, session.user_id)
    if session.status != "completed":
        raise HTTPException(status_code=400, detail="Assessment must be completed to view diagnostic results")
    return assessment_service.get_diagnostic_results(db, assessment_id=assessment_id)


@router.get("/users/{user_id}/assessments", response_model=List[AssessmentSessionRead])
def list_user_assessments(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """List all practice sessions for a user."""
    assert_same_user(caller_id, user_id)
    return assessment_service.get_user_assessments(db, user_id=user_id)


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

@router.post(
    "/assessments/{assessment_id}/responses",
    response_model=ResponseRead,
    status_code=201,
)
def create_response(
    assessment_id: int,
    response: ResponseCreate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """Store a single question response."""
    # Verify session exists, belongs to caller, and is not completed
    session = assessment_service.get_assessment(db, assessment_id=assessment_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assessment session not found")
    assert_same_user(caller_id, session.user_id)
    if session.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot submit responses to a completed assessment")
        
    # Verify question exists and belongs to this session's persisted selected-question IDs (fail closed)
    from app.services.question_service import get_question
    question = get_question(db, question_id=response.question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")
    if not session.question_ids or response.question_id not in session.question_ids:
        raise HTTPException(
            status_code=400,
            detail="Question does not belong to this assessment session",
        )

    if response.answer_text is not None and question.correct_answer is not None:
        # simple string match evaluation
        response.is_correct = response.answer_text.strip().lower() == question.correct_answer.strip().lower()
            
    return assessment_service.create_response(db=db, assessment_id=assessment_id, response=response)


@router.get(
    "/assessments/{assessment_id}/responses",
    response_model=List[ResponseRead],
)
def list_responses(
    assessment_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """Return all responses stored for a practice session."""
    session = assessment_service.get_assessment(db, assessment_id=assessment_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Assessment session not found")
    assert_same_user(caller_id, session.user_id)
    return assessment_service.get_responses(db, assessment_id=assessment_id)
