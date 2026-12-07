"""
app/services/question_service.py

Question bank service for SkillTwin-IR Phase 5.

Provides:
  - CRUD for questions
  - Filtering by skill / difficulty / question_type
  - Answer evaluation (deterministic MCQ comparison)
  - Question-skill mapping helpers
"""
from typing import Optional, List
from sqlalchemy.orm import Session

from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.schemas.question import QuestionCreate, AnswerFeedback


# ---------------------------------------------------------------------------
# Question CRUD
# ---------------------------------------------------------------------------

def get_question(db: Session, question_id: int) -> Optional[Question]:
    return db.query(Question).filter(Question.id == question_id).first()


def get_questions(
    db: Session,
    skill_id: Optional[int] = None,
    difficulty: Optional[str] = None,
    question_type: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> List[Question]:
    """Return questions optionally filtered by skill, difficulty, and type."""
    query = db.query(Question)

    if skill_id is not None:
        # Join via question_skills to filter by skill
        query = query.join(QuestionSkill, QuestionSkill.question_id == Question.id).filter(
            QuestionSkill.skill_id == skill_id
        )

    if difficulty:
        query = query.filter(Question.difficulty == difficulty)

    if question_type:
        query = query.filter(Question.question_type == question_type)

    return query.offset(skip).limit(limit).all()


def create_question(db: Session, question: QuestionCreate) -> Question:
    db_question = Question(**question.model_dump())
    db.add(db_question)
    db.commit()
    db.refresh(db_question)
    return db_question


# ---------------------------------------------------------------------------
# Question-Skill mappings
# ---------------------------------------------------------------------------

def create_question_skill(
    db: Session, question_id: int, skill_id: int, weight: float = 1.0
) -> QuestionSkill:
    qs = QuestionSkill(question_id=question_id, skill_id=skill_id, weight=weight)
    db.add(qs)
    db.commit()
    db.refresh(qs)
    return qs


def get_question_skills(db: Session, question_id: int) -> List[QuestionSkill]:
    return db.query(QuestionSkill).filter(QuestionSkill.question_id == question_id).all()


# ---------------------------------------------------------------------------
# Answer evaluation
# ---------------------------------------------------------------------------

def evaluate_answer(db: Session, question_id: int, submitted_answer: str) -> AnswerFeedback:
    """
    Evaluate a submitted answer against the stored correct_answer.

    For MCQ: simple case-insensitive string comparison.
    Returns AnswerFeedback with is_correct, explanation, and correct_answer.
    The correct_answer is revealed here — only call this AFTER the student submits.
    """
    question = get_question(db, question_id)
    if question is None:
        raise ValueError(f"Question {question_id} not found")

    is_correct = (
        question.correct_answer is not None
        and submitted_answer.strip().lower() == question.correct_answer.strip().lower()
    )

    return AnswerFeedback(
        is_correct=is_correct,
        explanation=question.explanation,
        correct_answer=question.correct_answer,
    )
