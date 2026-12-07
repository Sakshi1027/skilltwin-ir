from sqlalchemy import Column, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base

class StudentRole(Base):
    __tablename__ = "student_roles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), index=True, nullable=False)
    is_active = Column(Boolean, default=True)
    selected_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="student_roles")
    role = relationship("Role", back_populates="student_roles")
