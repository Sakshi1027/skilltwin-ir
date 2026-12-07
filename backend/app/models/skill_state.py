"""
app/models/skill_state.py  —  Phase 7 updated

New Bayesian fields:
  alpha                   – posterior alpha parameter (starts at 2.0, weak prior)
  beta                    – posterior beta parameter (starts at 2.0, weak prior)
  knowledge_estimate      – posterior mean = alpha / (alpha + beta)
  uncertainty             – posterior std = sqrt(alpha*beta / ((a+b)^2*(a+b+1)))
  observed_response_count – number of eligible answered responses processed
                            (= alpha + beta - 4; the initial prior of 4 is excluded)

Performance dimension fields (kept from Phase 2 schema):
  mastery              – deprecated placeholder; Bayesian knowledge_estimate is used instead.
                         Kept for backward migration safety; not written by Phase 7 logic.
  time_efficiency      – raw median response time in seconds (nullable-safe via Float default=0)
  error_stability      – fraction of responses that are NOT classified errors; requires error_type data
  hint_dependency      – fraction of answered attempts that used hints
  retention            – evidence from separated sessions (requires ≥24h gap)
  pressure_performance – evidence from explicitly timed sessions (unavailable in Phase 7)
"""
from decimal import Decimal
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Float, Numeric, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base

# Initial prior constants — identical to skill_twin_service.PRIOR_ALPHA / PRIOR_BETA
_PRIOR_ALPHA = Decimal("2.0")
_PRIOR_BETA  = Decimal("2.0")


class SkillState(Base):
    __tablename__ = "skill_states"

    id       = Column(Integer, primary_key=True, index=True)
    user_id  = Column(Integer, ForeignKey("users.id",  ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills.id", ondelete="CASCADE"), index=True, nullable=False)

    # ------------------------------------------------------------------ #
    # Bayesian Beta-Bernoulli knowledge estimate                           #
    # ------------------------------------------------------------------ #
    alpha                   = Column(Numeric(10, 4), nullable=False, default=_PRIOR_ALPHA)
    beta                    = Column(Numeric(10, 4), nullable=False, default=_PRIOR_BETA)
    knowledge_estimate      = Column(Numeric(10, 6), nullable=False, default=Decimal("0.5"))
    uncertainty             = Column(Numeric(10, 6), nullable=False, default=Decimal("0.223607"))
    observed_response_count = Column(Integer,        nullable=False, default=0)

    # ------------------------------------------------------------------ #
    # Performance dimensions (Phase 2 — kept, some updated in Phase 7)   #
    # ------------------------------------------------------------------ #
    mastery              = Column(Float, nullable=False, default=0.0)   # deprecated placeholder
    time_efficiency      = Column(Float, nullable=False, default=0.0)
    error_stability      = Column(Float, nullable=False, default=0.0)
    hint_dependency      = Column(Float, nullable=False, default=0.0)
    retention            = Column(Float, nullable=False, default=0.0)
    pressure_performance = Column(Float, nullable=False, default=0.0)

    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (UniqueConstraint('user_id', 'skill_id', name='uq_skill_state'),)

    user  = relationship("User",  back_populates="skill_states")
    skill = relationship("Skill", back_populates="skill_states")
