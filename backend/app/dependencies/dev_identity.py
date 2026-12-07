"""
Development-only identity dependency for SkillTwin-IR.

NOTE: X-User-ID is a development identity mechanism used to enforce per-student
resource isolation during local development and testing. It is NOT production
authentication (no cryptographic tokens, signatures, or password verification).
"""

from typing import Optional

from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User


def require_dev_user_id(
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    db: Session = Depends(get_db),
) -> int:
    """Require a valid, existing positive integer user ID in the X-User-ID header."""
    if x_user_id is None or not x_user_id.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-User-ID development identity header",
        )

    try:
        uid = int(x_user_id.strip())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid X-User-ID header: must be a positive integer",
        )

    if uid <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid X-User-ID header: must be a positive integer",
        )

    user = db.query(User).filter(User.id == uid).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Unknown development user identity: {uid}",
        )

    return uid


def assert_same_user(caller_id: int, target_user_id: Optional[int]) -> int:
    """Verify that an optional path/query/body user_id matches the X-User-ID caller."""
    if target_user_id is not None and target_user_id != caller_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access or modify another user's resource",
        )
    return caller_id


def resolve_dev_user_id(
    caller_id: int = Depends(require_dev_user_id),
    user_id: Optional[int] = Query(
        None,
        description="Optional user_id query parameter; must match X-User-ID if provided",
    ),
) -> int:
    """
    Resolve the development user ID from X-User-ID and reject conflicting query user_id.
    Query parameters can never override X-User-ID.
    """
    return assert_same_user(caller_id, user_id)
