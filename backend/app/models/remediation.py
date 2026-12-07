"""
app/models/remediation.py  —  Phase 10

Remediation Plan & Activity models for the Personalized Remediation Engine.

RemediationPlan:
  Represents a personalized learning plan generated for a student targeting a
  specific skill. Created from Phase 9 Root Cause Analysis output.

RemediationActivity:
  An individual activity within a plan — concept review, guided practice,
  question practice, or revision — ordered by priority and dependency chain.

Constraints:
  - Plans cascade-delete their activities.
  - Plans reference users and skills via foreign keys.
  - Activities optionally reference a practice question.
  - Status transitions: NOT_STARTED → IN_PROGRESS → COMPLETED (forward only).
"""

from sqlalchemy import (
    Column, Integer, String, DateTime, Float, ForeignKey, Text,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


# ---------------------------------------------------------------------------
# Plan status constants
# ---------------------------------------------------------------------------
PLAN_NOT_STARTED = "NOT_STARTED"
PLAN_IN_PROGRESS = "IN_PROGRESS"
PLAN_COMPLETED = "COMPLETED"
PLAN_ABANDONED = "ABANDONED"

VALID_PLAN_STATUSES = {PLAN_NOT_STARTED, PLAN_IN_PROGRESS, PLAN_COMPLETED, PLAN_ABANDONED}

# ---------------------------------------------------------------------------
# Activity status constants
# ---------------------------------------------------------------------------
ACTIVITY_NOT_STARTED = "NOT_STARTED"
ACTIVITY_IN_PROGRESS = "IN_PROGRESS"
ACTIVITY_COMPLETED = "COMPLETED"
ACTIVITY_SKIPPED = "SKIPPED"

VALID_ACTIVITY_STATUSES = {ACTIVITY_NOT_STARTED, ACTIVITY_IN_PROGRESS, ACTIVITY_COMPLETED, ACTIVITY_SKIPPED}

# ---------------------------------------------------------------------------
# Activity type constants
# ---------------------------------------------------------------------------
TYPE_CONCEPT_REVIEW = "CONCEPT_REVIEW"
TYPE_GUIDED_PRACTICE = "GUIDED_PRACTICE"
TYPE_QUESTION_PRACTICE = "QUESTION_PRACTICE"
TYPE_REVISION = "REVISION"

VALID_ACTIVITY_TYPES = {TYPE_CONCEPT_REVIEW, TYPE_GUIDED_PRACTICE, TYPE_QUESTION_PRACTICE, TYPE_REVISION}

# ---------------------------------------------------------------------------
# Priority constants
# ---------------------------------------------------------------------------
PRIORITY_HIGH = "HIGH"
PRIORITY_MEDIUM = "MEDIUM"
PRIORITY_LOW = "LOW"

VALID_PRIORITIES = {PRIORITY_HIGH, PRIORITY_MEDIUM, PRIORITY_LOW}


class RemediationPlan(Base):
    __tablename__ = "remediation_plans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status = Column(String, nullable=False, default=PLAN_NOT_STARTED)
    total_activities = Column(Integer, nullable=False, default=0)
    completed_activities = Column(Integer, nullable=False, default=0)
    estimated_duration_minutes = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="remediation_plans")
    target_skill = relationship("Skill")
    activities = relationship(
        "RemediationActivity",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="RemediationActivity.order_index",
    )
    reassessment_attempts = relationship(
        "ReassessmentAttempt",
        back_populates="remediation_plan",
        cascade="all, delete-orphan",
        order_by="ReassessmentAttempt.attempt_number",
    )


class RemediationActivity(Base):
    __tablename__ = "remediation_activities"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(
        Integer,
        ForeignKey("remediation_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    activity_type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    topic = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    priority = Column(String, nullable=False, default=PRIORITY_MEDIUM)
    estimated_duration_minutes = Column(Integer, nullable=False, default=15)
    status = Column(String, nullable=False, default=ACTIVITY_NOT_STARTED)
    order_index = Column(Integer, nullable=False, default=0)
    question_id = Column(
        Integer,
        ForeignKey("questions.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    plan = relationship("RemediationPlan", back_populates="activities")
    skill = relationship("Skill")
    question = relationship("Question")
