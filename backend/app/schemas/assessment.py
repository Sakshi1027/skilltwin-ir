"""
app/schemas/assessment.py

Assessment session schemas for SkillTwin-IR Phase 5.
"""
from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional


class AssessmentSessionCreate(BaseModel):
    user_id: int
    role_id: Optional[int] = None
    assessment_type: str = "practice"
    status: str = "in_progress"
    question_ids: Optional[List[int]] = None


class AssessmentSessionRead(BaseModel):
    id: int
    user_id: int
    role_id: Optional[int] = None
    assessment_type: str
    question_ids: Optional[List[int]] = None
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AssessmentSessionComplete(BaseModel):
    """Payload to mark a session complete."""
    status: str = "completed"

from app.schemas.question import QuestionPractice
from typing import List

class DiagnosticStartRequest(BaseModel):
    user_id: int

class DiagnosticStartResponse(BaseModel):
    assessment_session: AssessmentSessionRead
    questions: List[QuestionPractice]
    total_questions: int

class DiagnosticResultSummary(BaseModel):
    total_questions: int
    correct_count: int
    incorrect_count: int
    overall_accuracy: float
    total_time_seconds: int
    performance_by_skill: dict # e.g. {"Python": {"total": 2, "correct": 1, "accuracy": 50.0}}

