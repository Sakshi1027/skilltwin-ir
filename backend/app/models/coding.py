"""
app/models/coding.py  —  Phase 13

Coding Environment models for SkillTwin-IR:
  - CodingQuestion: Programming problem with sample & hidden test cases, starter code, resource limits.
  - CodingQuestionSkill: Many-to-many mapping between CodingQuestion and existing Skill taxonomy.
  - CodingSubmission: Persisted student code submissions with execution status, test counts, and Skill Twin idempotency.
"""

from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


# Execution status constants
STATUS_PENDING = "PENDING"
STATUS_ACCEPTED = "ACCEPTED"
STATUS_WRONG_ANSWER = "WRONG_ANSWER"
STATUS_COMPILATION_ERROR = "COMPILATION_ERROR"
STATUS_RUNTIME_ERROR = "RUNTIME_ERROR"
STATUS_TIME_LIMIT_EXCEEDED = "TIME_LIMIT_EXCEEDED"
STATUS_MEMORY_LIMIT_EXCEEDED = "MEMORY_LIMIT_EXCEEDED"
STATUS_INTERNAL_ERROR = "INTERNAL_ERROR"

VALID_SUBMISSION_STATUSES = {
    STATUS_PENDING,
    STATUS_ACCEPTED,
    STATUS_WRONG_ANSWER,
    STATUS_COMPILATION_ERROR,
    STATUS_RUNTIME_ERROR,
    STATUS_TIME_LIMIT_EXCEEDED,
    STATUS_MEMORY_LIMIT_EXCEEDED,
    STATUS_INTERNAL_ERROR,
}

SUPPORTED_LANGUAGES = ("python", "cpp", "java")


class CodingQuestion(Base):
    __tablename__ = "coding_questions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=False)
    difficulty = Column(String(32), nullable=False, index=True)  # "easy" | "medium" | "hard"
    constraints = Column(Text, nullable=True)
    input_format = Column(Text, nullable=True)
    output_format = Column(Text, nullable=True)

    # Visible sample test cases: [{"input": "...", "expected_output": "...", "explanation": "..."}]
    sample_test_cases = Column(JSON, nullable=False, default=list)

    # Hidden test cases: [{"input": "...", "expected_output": "..."}]
    # NEVER exposed to frontend API responses.
    hidden_test_cases = Column(JSON, nullable=False, default=list)

    # Supported languages & starter templates
    supported_languages = Column(JSON, nullable=False, default=lambda: ["python", "cpp", "java"])
    starter_code = Column(JSON, nullable=False, default=dict)

    # Resource limits
    time_limit_seconds = Column(Float, nullable=False, default=2.0)
    memory_limit_mb = Column(Integer, nullable=False, default=256)

    is_active = Column(Boolean, nullable=False, default=True)
    source = Column(String(64), nullable=True, default="manual_seed")
    content_hash = Column(String(64), nullable=True, index=True)
    generation_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    question_skills = relationship(
        "CodingQuestionSkill", back_populates="coding_question", cascade="all, delete-orphan"
    )
    submissions = relationship(
        "CodingSubmission", back_populates="coding_question", cascade="all, delete-orphan"
    )


class CodingQuestionSkill(Base):
    __tablename__ = "coding_question_skills"

    id = Column(Integer, primary_key=True, index=True)
    coding_question_id = Column(
        Integer,
        ForeignKey("coding_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    weight = Column(Float, nullable=False, default=1.0)

    __table_args__ = (
        UniqueConstraint("coding_question_id", "skill_id", name="uq_coding_question_skill"),
    )

    coding_question = relationship("CodingQuestion", back_populates="question_skills")
    skill = relationship("Skill")


class CodingSubmission(Base):
    __tablename__ = "coding_submissions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    coding_question_id = Column(
        Integer,
        ForeignKey("coding_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    idempotency_key = Column(String(64), nullable=False)
    request_fingerprint = Column(String(64), nullable=True)
    language = Column(String(32), nullable=False)
    source_code = Column(Text, nullable=False)

    status = Column(String(64), nullable=False, index=True)
    passed_tests = Column(Integer, nullable=False, default=0)
    failed_tests = Column(Integer, nullable=False, default=0)
    total_tests = Column(Integer, nullable=False, default=0)
    execution_time_ms = Column(Integer, nullable=True)
    memory_used_kb = Column(Integer, nullable=True)

    compile_output = Column(Text, nullable=True)
    runtime_output = Column(Text, nullable=True)

    # Snapshot of skill IDs mapped to the question at submission time
    skill_ids = Column(JSON, nullable=False, default=list)
    # Safe evaluation metadata (aggregate stats only — NO hidden test inputs/outputs)
    evaluation_metadata = Column(JSON, nullable=False, default=dict)

    # Skill Twin Bayesian integration idempotency flags
    skill_twin_processed = Column(Boolean, nullable=False, default=False)
    skill_twin_eligible = Column(Boolean, nullable=False, default=False)

    submitted_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_coding_submission_user_idempotency"),
    )

    # Relationships
    user = relationship("User", back_populates="coding_submissions")
    coding_question = relationship("CodingQuestion", back_populates="submissions")
