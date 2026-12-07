"""
app/models/response.py  —  Phase 7 updated

New fields:
  is_answered         – True for a genuine attempt; False for an explicitly skipped question.
                        Defaults to True so existing rows remain unchanged.
                        The Skill Twin must NOT update Bayesian evidence for skipped questions.
  skill_twin_processed– Idempotency guard. Set to True after the Skill Twin service has
                        processed this response. Prevents double-counting on retried requests.
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, Float
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class Response(Base):
    __tablename__ = "responses"

    id                   = Column(Integer, primary_key=True, index=True)
    assessment_session_id= Column(Integer, ForeignKey("assessment_sessions.id", ondelete="CASCADE"),
                                  index=True, nullable=False)
    question_id          = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"),
                                  index=True, nullable=False)
    is_correct           = Column(Boolean, nullable=True)
    response_time_seconds= Column(Integer, nullable=False)
    attempts             = Column(Integer, nullable=False, default=1)
    hints_used           = Column(Integer, nullable=False, default=0)
    answer_text          = Column(String,  nullable=True)
    error_type           = Column(String,  nullable=True)
    confidence           = Column(Float,   nullable=True)
    submitted_at         = Column(DateTime(timezone=True), server_default=func.now())

    # Phase 7 additions
    is_answered          = Column(Boolean, nullable=False, default=True)
    skill_twin_processed = Column(Boolean, nullable=False, default=False,
                                  index=True)   # index for batch queries

    assessment_session = relationship("AssessmentSession", back_populates="responses")
    question           = relationship("Question",          back_populates="responses")
