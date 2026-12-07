"""
app/models/question_generation.py

Staging table for controlled LLM-assisted question generation, validation,
and review before promotion into `questions` or `coding_questions`.
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON
from sqlalchemy.sql import func
from .base import Base


DRAFT_STATUS_PENDING = "PENDING"
DRAFT_STATUS_VALIDATED = "VALIDATED"
DRAFT_STATUS_REJECTED = "REJECTED"
DRAFT_STATUS_PROMOTED = "PROMOTED"


class GeneratedQuestionDraft(Base):
    __tablename__ = "generated_question_drafts"

    id = Column(Integer, primary_key=True, index=True)
    target_table = Column(String(32), nullable=False)  # "questions" | "coding_questions"
    skill_ids = Column(JSON, nullable=False, default=list)
    question_type = Column(String(64), nullable=False)  # "mcq" | "short_answer" | "coding"
    question_subtype = Column(String(64), nullable=False)  # conceptual_mcq, scenario_based, output_prediction, etc.
    difficulty = Column(String(32), nullable=False)  # "easy" | "medium" | "hard"
    payload = Column(JSON, nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)
    source = Column(String(64), nullable=False, default="llm_generated")
    provider = Column(String(64), nullable=True)
    model = Column(String(128), nullable=True)
    validation_status = Column(String(32), nullable=False, default=DRAFT_STATUS_PENDING, index=True)
    validation_errors = Column(JSON, nullable=False, default=list)
    sandbox_verified = Column(Boolean, nullable=False, default=False)
    promoted_question_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    promoted_at = Column(DateTime(timezone=True), nullable=True)
