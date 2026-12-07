"""
app/schemas/readiness.py  —  Phase 15

Pydantic schemas for Explainable, Evidence-Based Readiness Prediction.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel


class PrerequisiteGapDetail(BaseModel):
    prerequisite_skill_id: int
    prerequisite_skill_name: str
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_responses: int = 0
    reason: str


class SkillReadinessItem(BaseModel):
    skill_id: int
    skill_name: str
    category: Optional[str] = None
    importance: float
    required_level: float
    classification: str  # DEMONSTRATED | NEEDS_IMPROVEMENT | INSUFFICIENT_EVIDENCE | NOT_ASSESSED | PREREQUISITE_GAP
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_responses: int = 0
    resume_detected: bool = False
    coding_attempts: int = 0
    coding_accepted: int = 0
    prerequisite_gaps: List[PrerequisiteGapDetail] = []
    explanation: str


class MockInterviewSupportingSignal(BaseModel):
    completed_interviews: int = 0
    average_score_percentage: Optional[float] = None
    note: str = (
        "Mock Interview analytics are a separate supporting signal and do not "
        "update Bayesian Skill Twin mastery."
    )


class ReassessmentSupportingSignal(BaseModel):
    total_attempts: int = 0
    latest_outcome: Optional[str] = None
    latest_delta: Optional[float] = None


class RecommendedNextAction(BaseModel):
    action_type: str  # DIAGNOSTIC | REMEDIATION | PRACTICE | REASSESSMENT
    skill_id: Optional[int] = None
    skill_name: Optional[str] = None
    title: str
    description: str
    route: str


class ReadinessAssessmentResponse(BaseModel):
    user_id: int
    role_id: int
    role_name: str
    readiness_status: str  # READY | DEVELOPING | NOT_READY | PARTIAL_EVIDENCE | INSUFFICIENT_EVIDENCE
    assessed_skill_readiness: Optional[float] = None  # 0..100 across sufficiently assessed skills only
    readiness_estimate: Optional[float] = None  # Deprecated alias for assessed_skill_readiness (backwards compatibility)
    evidence_coverage_pct: float
    confidence_level: str  # HIGH | MODERATE | LOW | INSUFFICIENT
    average_uncertainty: Optional[float] = None
    total_required_skills: int
    demonstrated_count: int
    needs_improvement_count: int
    insufficient_evidence_count: int
    not_assessed_count: int
    prerequisite_gap_count: int
    skill_breakdown: List[SkillReadinessItem] = []
    foundational_gaps: List[PrerequisiteGapDetail] = []
    explanations: List[str] = []
    recommended_actions: List[RecommendedNextAction] = []
    mock_interview_signal: MockInterviewSupportingSignal
    reassessment_signal: ReassessmentSupportingSignal
    methodology_disclaimer: str = (
        "This is a deterministic prototype readiness estimate grounded in observed "
        "Bayesian Skill Twin evidence and strict prerequisite rules. It is NOT a "
        "validated hiring prediction."
    )
