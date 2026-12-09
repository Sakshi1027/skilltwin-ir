"""
Authentication & identity dependency for SkillTwin-IR.

In production (ENVIRONMENT=production):
  - Only signed Bearer JWT access tokens are accepted.
  - X-User-ID is completely rejected.

In development/test (ENVIRONMENT!=production):
  - Bearer JWT access tokens are accepted and preferred when present.
  - X-User-ID is preserved as a development/test fallback when no Bearer token is sent.
"""

from typing import Optional

from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.services.auth_service import is_production, verify_access_token


def require_dev_user_id(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    db: Session = Depends(get_db),
) -> int:
    """
    Authenticate the caller via Bearer JWT, or (in non-production only) X-User-ID.
    """
    if authorization is not None and authorization.strip():
        parts = authorization.strip().split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format",
            )
        uid = verify_access_token(parts[1].strip())
        user = db.query(User).filter(User.id == uid).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authenticated user no longer exists",
            )
        return uid

    if is_production():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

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
    """Verify that an optional path/query/body user_id matches the authenticated caller."""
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
        description="Optional user_id query parameter; must match authenticated user if provided",
    ),
) -> int:
    """
    Resolve the authenticated user ID and reject conflicting query user_id.
    Query parameters can never override the authenticated identity.
    """
    return assert_same_user(caller_id, user_id)
