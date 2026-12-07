"""
app/models/timed_practice.py  —  Phase 12

Timed Practice models for SkillTwin-IR.

TimedPracticeSession:
  Represents a time-constrained technical practice session.
  Server is the single source of truth for time:
    - started_at
    - expires_at
    - submitted_at
    - total_duration_seconds
    - actual_elapsed_seconds
    - status: IN_PROGRESS | COMPLETED | EXPIRED | ABANDONED
  Stores configured parameters, selected question IDs, and per-question timing data.
"""

from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, JSON, Text, Boolean,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


# Status constants
TIMED_SESSION_IN_PROGRESS = "IN_PROGRESS"
TIMED_SESSION_COMPLETED = "COMPLETED"
TIMED_SESSION_EXPIRED = "EXPIRED"
TIMED_SESSION_ABANDONED = "ABANDONED"

VALID_TIMED_SESSION_STATUSES = {
    TIMED_SESSION_IN_PROGRESS,
    TIMED_SESSION_COMPLETED,
    TIMED_SESSION_EXPIRED,
    TIMED_SESSION_ABANDONED,
}


class TimedPracticeSession(Base):
    __tablename__ = "timed_practice_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    assessment_session_id = Column(
        Integer,
        ForeignKey("assessment_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    
    # Timing configuration and server-side tracking (UTC timestamps)
    total_duration_seconds = Column(Integer, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    actual_elapsed_seconds = Column(Integer, nullable=True)
    
    status = Column(String, nullable=False, default=TIMED_SESSION_IN_PROGRESS)
    
    # Configuration metadata
    skill_ids = Column(JSON, nullable=True)          # List of selected skill IDs (optional, None for all)
    difficulty = Column(String, nullable=True)       # "easy" | "medium" | "hard" | None for mixed
    total_questions = Column(Integer, nullable=False)
    question_ids = Column(JSON, nullable=False)      # Ordered list of question IDs for this session
    
    # Question-level timing logs & metrics
    # Format: { str(question_id): { "first_displayed_at": "...", "submitted_at": "...", "time_spent_seconds": 15, "revisit_count": 0 } }
    question_timing_data = Column(JSON, nullable=False, default=dict)
    
    # Performance analytics summary
    analytics_summary = Column(JSON, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", back_populates="timed_practice_sessions")
    assessment_session = relationship("AssessmentSession")
