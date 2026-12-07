from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON
from .base import Base

class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    question_text = Column(String, nullable=False)
    question_type = Column(String, nullable=False)          # "mcq" | "short_answer"
    difficulty = Column(String, nullable=False)              # "easy" | "medium" | "hard"
    options = Column(JSON, nullable=True)                    # list[str] for MCQ; None for short_answer
    correct_answer = Column(String, nullable=True)           # never sent to frontend before submission
    explanation = Column(String, nullable=True)
    evaluation_criteria = Column(JSON, nullable=True)        # optional rubric/key_concepts/synonyms; never sent pre-submission
    source = Column(String, nullable=True, default="manual_seed")
    content_hash = Column(String, nullable=True, index=True)
    generation_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    question_skills = relationship("QuestionSkill", back_populates="question", cascade="all, delete-orphan")
    responses = relationship("Response", back_populates="question", cascade="all, delete-orphan")
