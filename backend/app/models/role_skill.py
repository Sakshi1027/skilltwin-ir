from sqlalchemy import Column, Integer, ForeignKey, Float, UniqueConstraint
from sqlalchemy.orm import relationship
from .base import Base

class RoleSkill(Base):
    __tablename__ = "role_skills"

    id = Column(Integer, primary_key=True, index=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills.id", ondelete="CASCADE"), index=True, nullable=False)
    importance = Column(Float, nullable=False) # 0 to 1
    required_level = Column(Float, nullable=False) # 0 to 1

    __table_args__ = (UniqueConstraint('role_id', 'skill_id', name='uq_role_skill'),)

    role = relationship("Role", back_populates="role_skills")
    skill = relationship("Skill", back_populates="role_skills")
