"""
app/schemas/timed_practice.py  —  Phase 12

Pydantic schemas for Timed Practice Engine.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.question import QuestionPractice


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class TimedPracticeStartRequest(BaseModel):
    user_id: Optional[int] = None
    skill_ids: Optional[List[int]] = None
    difficulty: Optional[str] = None     # "easy" | "medium" | "hard" | None
    total_questions: int = Field(default=10, ge=3, le=50)
    duration_minutes: int = Field(default=20, ge=5, le=120)


class TimedPracticeResponseCreate(BaseModel):
    question_id: int
    answer_text: Optional[str] = None
    time_spent_seconds: int = Field(default=10, ge=0, le=7200)
    is_answered: Optional[bool] = None


# ---------------------------------------------------------------------------
# Question Timing Details
# ---------------------------------------------------------------------------

class QuestionTimingItem(BaseModel):
    question_id: int
    time_spent_seconds: int
    is_answered: bool
    is_correct: Optional[bool] = None
    submitted_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Response & Feedback Schemas
# ---------------------------------------------------------------------------

class TimedPracticeResponseFeedback(BaseModel):
    id: int
    question_id: int
    is_correct: Optional[bool] = None
    is_answered: bool
    time_spent_seconds: int
    submitted_at: Optional[datetime] = None


class TimedPracticeSessionRead(BaseModel):
    id: int
    user_id: int
    assessment_session_id: int
    total_duration_seconds: int
    started_at: datetime
    expires_at: datetime
    submitted_at: Optional[datetime] = None
    actual_elapsed_seconds: Optional[int] = None
    remaining_seconds: int
    status: str
    total_questions: int
    answered_questions: int
    questions: List[QuestionPractice] = []
    question_timing_data: Dict[str, Any] = {}
    difficulty: Optional[str] = None
    skill_ids: Optional[List[int]] = None

    class Config:
        from_attributes = True


class TimedPracticeHistoryItem(BaseModel):
    id: int
    assessment_session_id: int
    total_duration_seconds: int
    actual_elapsed_seconds: Optional[int] = None
    status: str
    total_questions: int
    attempted_questions: int
    correct_count: int
    accuracy_percentage: float
    started_at: datetime
    completed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Analytics Report Schemas
# ---------------------------------------------------------------------------

class SkillAccuracyTiming(BaseModel):
    skill_id: int
    skill_name: str
    total_questions: int
    attempted: int
    correct: int
    accuracy_percentage: float
    total_time_seconds: int
    avg_response_time_seconds: float


class DifficultyAccuracyTiming(BaseModel):
    difficulty: str
    total_questions: int
    attempted: int
    correct: int
    accuracy_percentage: float
    avg_response_time_seconds: float


class TimedPracticeReport(BaseModel):
    session_id: int
    user_id: int
    status: str
    total_duration_seconds: int
    actual_elapsed_seconds: int
    total_questions: int
    questions_attempted: int
    questions_skipped: int
    correct_count: int
    incorrect_count: int
    accuracy_percentage: float
    
    # Timing analytics (seconds)
    average_response_time_seconds: float
    median_response_time_seconds: float
    fastest_response_seconds: Optional[int] = None
    slowest_response_seconds: Optional[int] = None
    
    # Breakdowns
    per_skill_performance: List[SkillAccuracyTiming] = []
    per_difficulty_performance: List[DifficultyAccuracyTiming] = []
    per_question_timing: List[QuestionTimingItem] = []
    
    started_at: datetime
    completed_at: Optional[datetime] = None
    methodology_disclaimer: str = (
        "Timing and response metrics reflect observed test behavior under time constraints. "
        "Fast response times do not imply mastery, and deliberate problem-solving does not imply "
        "deficiency without calibrated, role-specific benchmarks."
    )
