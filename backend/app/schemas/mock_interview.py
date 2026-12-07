"""
app/schemas/mock_interview.py  —  Phase 14

Pydantic schemas for Mock Interview System.
Notice: Question correct_answer and explanation are NEVER included in public
pre-submission schemas.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class MockInterviewStartRequest(BaseModel):
    role_id: int
    interview_type: str = Field(..., min_length=1, max_length=64)   # technical | dsa | cs_fundamentals | mixed_technical
    difficulty: str = Field(..., min_length=1, max_length=32)       # easy | medium | hard | mixed
    total_questions: int = Field(default=5, ge=3, le=25)
    duration_minutes: int = Field(default=30, ge=5, le=120)


class MockInterviewAnswerRequest(BaseModel):
    interview_question_id: int
    answer_text: Optional[str] = Field(default=None, max_length=10000)
    is_answered: Optional[bool] = None


# ---------------------------------------------------------------------------
# Public Question & Submitted Answer Schemas (NO answer keys before submission)
# ---------------------------------------------------------------------------

class InterviewQuestionPublic(BaseModel):
    interview_question_id: int
    question_id: int
    sequence_number: int
    question_text: str
    question_type: str
    difficulty: str
    skill_names: List[str] = []
    # Submitted state (populated ONLY if this question has already been answered)
    is_submitted: bool = False
    submitted_answer_text: Optional[str] = None
    evaluation_status: Optional[str] = None
    score: Optional[float] = None
    max_score: Optional[float] = None
    feedback: Optional[Dict[str, Any]] = None


class InterviewAnswerRead(BaseModel):
    id: int
    interview_id: int
    interview_question_id: int
    answer_text: Optional[str] = None
    is_answered: bool
    submitted_at: datetime
    evaluation_status: str
    score: Optional[float] = None
    max_score: float
    feedback: Dict[str, Any] = {}
    evaluation_metadata: Dict[str, Any] = {}
    skill_twin_eligible: bool
    skill_twin_processed: bool

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Interview Session & History Schemas
# ---------------------------------------------------------------------------

class MockInterviewSessionRead(BaseModel):
    id: int
    user_id: int
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    interview_type: str
    difficulty: str
    total_questions: int
    answered_count: int
    duration_minutes: int
    started_at: datetime
    expires_at: datetime
    completed_at: Optional[datetime] = None
    remaining_seconds: int
    status: str
    overall_score: Optional[float] = None
    max_possible_score: Optional[float] = None
    questions: List[InterviewQuestionPublic] = []

    model_config = ConfigDict(from_attributes=True)


class MockInterviewHistoryItem(BaseModel):
    id: int
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    interview_type: str
    difficulty: str
    total_questions: int
    answered_count: int
    duration_minutes: int
    status: str
    overall_score: Optional[float] = None
    max_possible_score: Optional[float] = None
    started_at: datetime
    completed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Report Schemas
# ---------------------------------------------------------------------------

class ReportQuestionEvaluation(BaseModel):
    sequence_number: int
    interview_question_id: int
    question_id: int
    question_text: str
    difficulty: str
    skill_names: List[str] = []
    answer_text: Optional[str] = None
    is_answered: bool
    evaluation_status: str
    score: Optional[float] = None
    max_score: float = 10.0
    feedback: Dict[str, Any] = {}


class MockInterviewReport(BaseModel):
    interview_id: int
    user_id: int
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    interview_type: str
    difficulty: str
    status: str
    duration_minutes: int
    actual_duration_seconds: int
    total_questions: int
    answered_count: int
    unanswered_count: int
    assessable_count: int
    insufficient_evidence_count: int
    overall_score: Optional[float] = None
    max_possible_score: Optional[float] = None
    score_percentage: Optional[float] = None
    score_justification: str
    strengths: List[str] = []
    weak_areas: List[str] = []
    suggested_next_steps: List[str] = []
    skill_observations: List[Dict[str, Any]] = []
    per_question_evaluations: List[ReportQuestionEvaluation] = []
    started_at: datetime
    completed_at: Optional[datetime] = None
