"""
app/models/skill_dependency.py

Phase 8 — Directed Skill Dependency Graph.

Represents directed prerequisite edges G = (V, E) where:
  prerequisite_skill_id -> dependent_skill_id

Semantics:
  "prerequisite_skill is required to learn or effectively apply dependent_skill."

Constraints:
  - UniqueConstraint on (prerequisite_skill_id, dependent_skill_id)
  - CheckConstraint preventing self-dependencies (prerequisite_skill_id != dependent_skill_id)
  - CheckConstraint enforcing valid importance range (0.0 to 5.0)
  - ForeignKeys cascading on delete
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, UniqueConstraint, CheckConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class SkillDependency(Base):
    __tablename__ = "skill_dependencies"

    id = Column(Integer, primary_key=True, index=True)
    prerequisite_skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dependent_skill_id = Column(
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type = Column(String, nullable=False, default="prerequisite")
    importance = Column(Float, nullable=False, default=1.0)
    description = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "prerequisite_skill_id",
            "dependent_skill_id",
            name="uq_skill_dependency",
        ),
        CheckConstraint(
            "prerequisite_skill_id != dependent_skill_id",
            name="ck_no_self_dependency",
        ),
        CheckConstraint(
            "importance >= 0.0 AND importance <= 5.0",
            name="ck_importance_range",
        ),
    )

    prerequisite_skill = relationship(
        "Skill",
        foreign_keys=[prerequisite_skill_id],
        back_populates="prerequisite_edges",
    )
    dependent_skill = relationship(
        "Skill",
        foreign_keys=[dependent_skill_id],
        back_populates="dependent_edges",
    )
