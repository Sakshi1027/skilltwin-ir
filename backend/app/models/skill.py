from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base

class Skill(Base):
    __tablename__ = "skills"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False, unique=True)
    description = Column(String, nullable=True)
    category = Column(String, nullable=True)
    parent_skill_id = Column(Integer, ForeignKey("skills.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    parent_skill = relationship("Skill", remote_side=[id])
    role_skills = relationship("RoleSkill", back_populates="skill", cascade="all, delete-orphan")
    student_skills = relationship("StudentSkill", back_populates="skill", cascade="all, delete-orphan")
    question_skills = relationship("QuestionSkill", back_populates="skill", cascade="all, delete-orphan")
    skill_states = relationship("SkillState", back_populates="skill", cascade="all, delete-orphan")
    recommendations = relationship("Recommendation", back_populates="skill", cascade="all, delete-orphan")
    prerequisite_edges = relationship("SkillDependency", foreign_keys="SkillDependency.prerequisite_skill_id", back_populates="prerequisite_skill", cascade="all, delete-orphan")
    dependent_edges = relationship("SkillDependency", foreign_keys="SkillDependency.dependent_skill_id", back_populates="dependent_skill", cascade="all, delete-orphan")
