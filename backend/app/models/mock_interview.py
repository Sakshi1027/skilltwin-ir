"""
app/models/mock_interview.py  —  Phase 14

Mock Interview System models for SkillTwin-IR:
  - InterviewSession: Interview configuration, server-enforced deadline, status, overall score.
  - InterviewQuestion: Ordered, persisted question list for a specific interview (no duplicates).
  - InterviewAnswer: Student's submitted answer, deterministic rubric evaluation, and Skill Twin idempotency.
"""

from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


INTERVIEW_STATUS_IN_PROGRESS = "IN_PROGRESS"
INTERVIEW_STATUS_COMPLETED = "COMPLETED"
INTERVIEW_STATUS_EXPIRED = "EXPIRED"

VALID_INTERVIEW_STATUSES = {
    INTERVIEW_STATUS_IN_PROGRESS,
    INTERVIEW_STATUS_COMPLETED,
    INTERVIEW_STATUS_EXPIRED,
}

VALID_INTERVIEW_TYPES = {
    "technical",
    "dsa",
    "cs_fundamentals",
    "mixed_technical",
}

VALID_INTERVIEW_DIFFICULTIES = {
    "easy",
    "medium",
    "hard",
    "mixed",
}

EVAL_STATUS_EVALUATED = "EVALUATED"
EVAL_STATUS_PARTIALLY_ASSESSABLE = "PARTIALLY_ASSESSABLE"
EVAL_STATUS_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
EVAL_STATUS_UNANSWERED = "UNANSWERED"
EVAL_STATUS_FAILED = "EVALUATION_FAILED"


class InterviewSession(Base):
    __tablename__ = "mock_interview_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id = Column(
        Integer,
        ForeignKey("roles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    interview_type = Column(String(64), nullable=False)
    difficulty = Column(String(32), nullable=False)
    total_questions = Column(Integer, nullable=False)
    duration_minutes = Column(Integer, nullable=False)

    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    status = Column(String(32), nullable=False, default=INTERVIEW_STATUS_IN_PROGRESS, index=True)

    # Populated only when sufficient assessable answers exist
    overall_score = Column(Float, nullable=True)
    max_possible_score = Column(Float, nullable=True)

    config_metadata = Column(JSON, nullable=False, default=dict)
    report_summary = Column(JSON, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", back_populates="mock_interviews")
    role = relationship("Role")
    interview_questions = relationship(
        "InterviewQuestion",
        back_populates="interview",
        cascade="all, delete-orphan",
        order_by="InterviewQuestion.sequence_number",
    )
    answers = relationship(
        "InterviewAnswer",
        back_populates="interview",
        cascade="all, delete-orphan",
    )


class InterviewQuestion(Base):
    __tablename__ = "mock_interview_questions"

    id = Column(Integer, primary_key=True, index=True)
    interview_id = Column(
        Integer,
        ForeignKey("mock_interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id = Column(
        Integer,
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence_number = Column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("interview_id", "sequence_number", name="uq_interview_seq"),
        UniqueConstraint("interview_id", "question_id", name="uq_interview_question"),
    )

    interview = relationship("InterviewSession", back_populates="interview_questions")
    question = relationship("Question")
    answer = relationship(
        "InterviewAnswer",
        back_populates="interview_question",
        uselist=False,
        cascade="all, delete-orphan",
    )


class InterviewAnswer(Base):
    __tablename__ = "mock_interview_answers"

    id = Column(Integer, primary_key=True, index=True)
    interview_id = Column(
        Integer,
        ForeignKey("mock_interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    interview_question_id = Column(
        Integer,
        ForeignKey("mock_interview_questions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    answer_text = Column(Text, nullable=True)
    is_answered = Column(Boolean, nullable=False, default=True)
    submitted_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    evaluation_status = Column(String(64), nullable=False)
    score = Column(Float, nullable=True)
    max_score = Column(Float, nullable=False, default=10.0)

    feedback = Column(JSON, nullable=False, default=dict)
    evaluation_metadata = Column(JSON, nullable=False, default=dict)

    # Skill Twin Bayesian evidence idempotency
    skill_twin_processed = Column(Boolean, nullable=False, default=False)
    skill_twin_eligible = Column(Boolean, nullable=False, default=False)

    interview = relationship("InterviewSession", back_populates="answers")
    interview_question = relationship("InterviewQuestion", back_populates="answer")
