from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .base import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    token_jti = Column(String(64), unique=True, index=True, nullable=False)
    token_hash = Column(String(64), nullable=False)
    family_id = Column(String(64), index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    replaced_by_jti = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="refresh_tokens")


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"

    key = Column(String(255), primary_key=True)
    window_start = Column(DateTime(timezone=True), nullable=False)
    attempt_count = Column(Integer, nullable=False, default=1)
