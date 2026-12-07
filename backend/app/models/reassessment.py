"""
app/models/reassessment.py  —  Phase 11

Reassessment and Progress Tracking models for SkillTwin-IR.

ReassessmentAttempt:
  Represents a post-remediation reassessment session linked to a remediation plan.
  Preserves an immutable pre-remediation baseline snapshot for all evaluated skills,
  links to an AssessmentSession, records attempt number, and stores before-and-after
  comparison results upon completion.
"""

from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, JSON, Text,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


# Status constants
REASSESSMENT_IN_PROGRESS = "IN_PROGRESS"
REASSESSMENT_COMPLETED = "COMPLETED"
REASSESSMENT_ABANDONED = "ABANDONED"

VALID_REASSESSMENT_STATUSES = {
    REASSESSMENT_IN_PROGRESS,
    REASSESSMENT_COMPLETED,
    REASSESSMENT_ABANDONED,
}

# Comparison outcome constants
COMPARISON_PENDING = "PENDING"
COMPARISON_ESTIMATED_IMPROVEMENT = "ESTIMATED_IMPROVEMENT"
COMPARISON_NO_CLEAR_CHANGE = "NO_CLEAR_CHANGE"
COMPARISON_POSSIBLE_DECLINE = "POSSIBLE_DECLINE"
COMPARISON_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_COMPARISON_EVIDENCE"

VALID_COMPARISON_STATUSES = {
    COMPARISON_PENDING,
    COMPARISON_ESTIMATED_IMPROVEMENT,
    COMPARISON_NO_CLEAR_CHANGE,
    COMPARISON_POSSIBLE_DECLINE,
    COMPARISON_INSUFFICIENT_EVIDENCE,
}


class ReassessmentAttempt(Base):
    __tablename__ = "reassessment_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    remediation_plan_id = Column(
        Integer,
        ForeignKey("remediation_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    assessment_session_id = Column(
        Integer,
        ForeignKey("assessment_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    attempt_number = Column(Integer, nullable=False, default=1)
    baseline_snapshot = Column(JSON, nullable=False)
    question_ids = Column(JSON, nullable=True)
    status = Column(String, nullable=False, default=REASSESSMENT_IN_PROGRESS)
    overall_comparison_status = Column(String, nullable=False, default=COMPARISON_PENDING)
    results_summary = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", back_populates="reassessment_attempts")
    remediation_plan = relationship("RemediationPlan", back_populates="reassessment_attempts")
    assessment_session = relationship("AssessmentSession")
    target_skill = relationship("Skill")
