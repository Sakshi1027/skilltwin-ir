"""
app/routers/questions.py

Question bank API router for SkillTwin-IR Phase 5.

Practice-safe design:
  - GET /questions          → QuestionPractice list (no correct_answer)
  - GET /questions/{id}     → QuestionPractice single (no correct_answer)
  - POST /questions/{id}/evaluate → evaluate submitted answer; returns feedback

Admin/internal:
  - POST /questions         → create question (internal use only)
"""
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.question import (
    QuestionRead,
    QuestionCreate,
    QuestionPractice,
    AnswerSubmit,
    AnswerFeedback,
)
from app.services import question_service

router = APIRouter()


# ---------------------------------------------------------------------------
# Practice-safe listing endpoints
# ---------------------------------------------------------------------------

@router.get("/questions", response_model=List[QuestionPractice])
def list_questions(
    skill_id: Optional[int] = Query(None, description="Filter by skill ID"),
    difficulty: Optional[str] = Query(None, description="easy | medium | hard"),
    question_type: Optional[str] = Query(None, description="mcq | short_answer"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """
    Return a list of questions, optionally filtered.
    correct_answer is NOT included — safe to expose to the browser.
    """
    return question_service.get_questions(
        db,
        skill_id=skill_id,
        difficulty=difficulty,
        question_type=question_type,
        skip=skip,
        limit=limit,
    )


@router.get("/questions/{question_id}", response_model=QuestionPractice)
def get_question(question_id: int, db: Session = Depends(get_db)):
    """
    Return a single question.
    correct_answer is NOT included — safe to expose to the browser.
    """
    question = question_service.get_question(db, question_id=question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")
    return question


# ---------------------------------------------------------------------------
# Answer evaluation endpoint
# ---------------------------------------------------------------------------

@router.post("/questions/{question_id}/evaluate", response_model=AnswerFeedback)
def evaluate_answer(
    question_id: int,
    payload: AnswerSubmit,
    db: Session = Depends(get_db),
):
    """
    Evaluate a student's submitted answer.

    Returns is_correct, explanation, and the correct_answer (revealed only now).
    The actual response storage happens through the assessment session endpoint.
    """
    question = question_service.get_question(db, question_id=question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")

    try:
        feedback = question_service.evaluate_answer(db, question_id, payload.answer_text)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return feedback


# ---------------------------------------------------------------------------
# Admin / internal endpoints
# ---------------------------------------------------------------------------

@router.post("/questions", response_model=QuestionRead, status_code=201)
def create_question(question: QuestionCreate, db: Session = Depends(get_db)):
    """Create a question (internal seeding / admin use)."""
    return question_service.create_question(db=db, question=question)
