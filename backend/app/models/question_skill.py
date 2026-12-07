from sqlalchemy import Column, Integer, ForeignKey, Float, UniqueConstraint
from sqlalchemy.orm import relationship
from .base import Base

class QuestionSkill(Base):
    __tablename__ = "question_skills"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills.id", ondelete="CASCADE"), index=True, nullable=False)
    weight = Column(Float, nullable=False)

    __table_args__ = (UniqueConstraint('question_id', 'skill_id', name='uq_question_skill'),)

    question = relationship("Question", back_populates="question_skills")
    skill = relationship("Skill", back_populates="question_skills")
