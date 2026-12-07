from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base

class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    role_skills = relationship("RoleSkill", back_populates="role", cascade="all, delete-orphan")
    student_roles = relationship("StudentRole", back_populates="role", cascade="all, delete-orphan")
