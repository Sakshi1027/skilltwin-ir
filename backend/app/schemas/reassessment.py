"""
app/schemas/reassessment.py  —  Phase 11

Pydantic schemas for Reassessment & Progress Tracking.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.question import QuestionPractice


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class ReassessmentStartRequest(BaseModel):
    plan_id: int
    user_id: Optional[int] = None
    target_question_count: int = Field(default=10, ge=3, le=25)


class ReassessmentResponseCreate(BaseModel):
    question_id: int
    answer_text: Optional[str] = None
    response_time_seconds: int = Field(default=10, ge=0)
    is_answered: Optional[bool] = None


# ---------------------------------------------------------------------------
# Metrics & Comparison schemas
# ---------------------------------------------------------------------------

class BaselineSkillMetric(BaseModel):
    skill_id: int
    skill_name: str
    skill_category: Optional[str] = None
    alpha: float
    beta: float
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_response_count: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    evidence_status: str = "AVAILABLE"  # "AVAILABLE" | "INSUFFICIENT_EVIDENCE"


class SkillComparisonResult(BaseModel):
    skill_id: int
    skill_name: str
    skill_category: Optional[str] = None
    baseline_estimate: Optional[float] = None
    post_estimate: Optional[float] = None
    baseline_uncertainty: Optional[float] = None
    post_uncertainty: Optional[float] = None
    baseline_responses: int = 0
    post_responses: int = 0
    reassessment_questions: int = 0
    reassessment_correct: int = 0
    reassessment_incorrect: int = 0
    delta_knowledge_estimate: Optional[float] = None
    delta_uncertainty: Optional[float] = None
    comparison_status: str
    interpretation: str


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class ReassessmentResponseFeedback(BaseModel):
    id: int
    question_id: int
    is_correct: Optional[bool] = None
    is_answered: bool
    response_time_seconds: int
    submitted_at: Optional[datetime] = None


class ReassessmentAttemptRead(BaseModel):
    id: int
    user_id: int
    remediation_plan_id: int
    assessment_session_id: int
    target_skill_id: int
    target_skill_name: str
    attempt_number: int
    status: str
    overall_comparison_status: str
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    questions: List[QuestionPractice] = []
    total_questions: int = 0
    answered_questions: int = 0
    baseline_snapshot: Dict[str, Any] = {}
    results_summary: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class ReassessmentComparisonReport(BaseModel):
    attempt_id: int
    user_id: int
    plan_id: int
    target_skill_id: int
    target_skill_name: str
    attempt_number: int
    overall_comparison_status: str
    overall_summary: str
    skills_evaluated: List[SkillComparisonResult] = []
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    methodology_disclaimer: str = (
        "Reassessment compares Bayesian knowledge estimates before and after remediation based on verified "
        "student responses. An increase in the posterior mean indicates estimated improvement under the model, "
        "not definitive proof of learning. Baseline estimates labeled INSUFFICIENT_EVIDENCE cannot support reliable "
        "before-and-after change metrics."
    )


class ReassessmentHistoryItem(BaseModel):
    id: int
    remediation_plan_id: int
    assessment_session_id: int
    target_skill_id: int
    target_skill_name: str
    attempt_number: int
    status: str
    overall_comparison_status: str
    total_questions: int = 0
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True
