"""
app/schemas/question.py

Question schemas for SkillTwin-IR Phase 5.

Two separate response models:
  - QuestionRead       → full record including correct_answer (admin / internal)
  - QuestionPractice   → practice-safe; excludes correct_answer and explanation
                         (returned to frontend BEFORE submission)

The split prevents the browser from ever seeing the answer before submission.
"""
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List


class QuestionBase(BaseModel):
    question_text: str
    question_type: str          # "mcq" | "short_answer"
    difficulty: str             # "easy" | "medium" | "hard"
    options: Optional[List[str]] = None      # MCQ choices; None for short_answer
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None


class QuestionCreate(QuestionBase):
    pass


class QuestionRead(QuestionBase):
    """Full record — includes correct_answer. Use for admin/internal routes only."""
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class QuestionPractice(BaseModel):
    """
    Practice-safe question response.
    correct_answer and explanation are deliberately omitted so they are
    never sent to the frontend before the student submits an answer.
    """
    id: int
    question_text: str
    question_type: str
    difficulty: str
    options: Optional[List[str]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AnswerSubmit(BaseModel):
    """Payload the frontend sends when the student submits an answer."""
    question_id: int
    answer_text: str
    response_time_seconds: int = 0


class AnswerFeedback(BaseModel):
    """Returned after evaluation — reveals correctness + explanation."""
    is_correct: bool
    explanation: Optional[str] = None
    correct_answer: Optional[str] = None   # revealed only after submission


class QuestionSkillCreate(BaseModel):
    question_id: int
    skill_id: int
    weight: float = 1.0


class QuestionSkillRead(QuestionSkillCreate):
    id: int

    class Config:
        from_attributes = True
