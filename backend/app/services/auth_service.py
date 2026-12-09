"""
Production authentication service for SkillTwin-IR (Phase 19B).

Provides:
- Argon2id password hashing and verification.
- Short-lived HS256 access JWTs (15-minute expiry).
- Long-lived refresh tokens (7-day expiry) stored as SHA-256 hashes in PostgreSQL
  with family-based rotation and reuse detection.
- Cross-origin CSRF double-submit + Origin verification for cookie endpoints.
- PostgreSQL-backed rate limiting shared across replicas.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from urllib.parse import urlsplit

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request, Response, status
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.models.refresh_token import AuthRateLimit, RefreshToken

DEV_INSECURE_JWT_SECRET = "dev-only-insecure-secret-change-in-production"

_password_hasher = PasswordHasher()


def is_production() -> bool:
    return (settings.ENVIRONMENT or "").strip().lower() == "production"


def _get_jwt_secret() -> str:
    secret = (settings.JWT_SECRET or "").strip()
    if is_production() and (not secret or secret == DEV_INSECURE_JWT_SECRET):
        raise RuntimeError(
            "JWT_SECRET must be set to a strong secret in production."
        )
    return secret or DEV_INSECURE_JWT_SECRET


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def verify_access_token(token: str) -> int:
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )

    try:
        uid = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        ) from exc

    if uid <= 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        )
    return uid


def _create_refresh_jwt(user_id: int, jti: str, family_id: str, expires_at: datetime) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": jti,
        "fam": family_id,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def issue_token_pair(
    db: Session,
    user_id: int,
    family_id: Optional[str] = None,
) -> Tuple[str, str, str, datetime]:
    """
    Create a short-lived access JWT, a new persisted refresh JWT, and a CSRF token.
    Returns (access_token, refresh_token, csrf_token, refresh_expires_at).
    """
    jti = secrets.token_hex(24)
    fam = family_id or secrets.token_hex(16)
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    refresh_token = _create_refresh_jwt(user_id, jti=jti, family_id=fam, expires_at=expires_at)

    db_token = RefreshToken(
        user_id=user_id,
        token_jti=jti,
        token_hash=_hash_token(refresh_token),
        family_id=fam,
        expires_at=expires_at,
    )
    db.add(db_token)
    db.commit()

    access_token = create_access_token(user_id)
    csrf_token = secrets.token_urlsafe(32)
    return access_token, refresh_token, csrf_token, expires_at


def _cookie_settings() -> Tuple[bool, str]:
    secure = (
        settings.COOKIE_SECURE
        if settings.COOKIE_SECURE is not None
        else is_production()
    )
    samesite = (
        settings.COOKIE_SAMESITE
        if settings.COOKIE_SAMESITE is not None
        else ("none" if is_production() else "lax")
    )
    return secure, samesite


def set_auth_cookies(
    response: Response,
    refresh_token: str,
    csrf_token: str,
) -> None:
    secure, samesite = _cookie_settings()
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/auth",
        max_age=max_age,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/auth",
        max_age=max_age,
    )


def clear_auth_cookies(response: Response) -> None:
    secure, samesite = _cookie_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path="/auth",
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/auth",
        secure=secure,
        samesite=samesite,
    )


def _allowed_origins_set() -> set[str]:
    origins = {settings.FRONTEND_URL.rstrip("/")}
    if settings.ALLOWED_ORIGINS:
        for origin in settings.ALLOWED_ORIGINS.split(","):
            cleaned = origin.strip().rstrip("/")
            if cleaned:
                origins.add(cleaned)
    if not is_production():
        origins.update({
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        })
    return origins


def _extract_origin_from_headers(request: Request) -> Optional[str]:
    origin = request.headers.get("origin")
    if origin is not None:
        parsed = urlsplit(origin.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.path and not parsed.query:
            return f"{parsed.scheme}://{parsed.netloc}"
        return ""

    referer = request.headers.get("referer")
    if referer is not None:
        parsed = urlsplit(referer.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}"
        return ""

    return None


def verify_csrf(request: Request) -> None:
    """
    Enforce double-submit CSRF cookie+header verification and Origin/Referer validation
    on cookie-authenticated endpoints (/auth/refresh, /auth/logout).
    In production, a valid trusted Origin (or Referer fallback) is mandatory.
    """
    extracted_origin = _extract_origin_from_headers(request)
    allowed = _allowed_origins_set()

    if extracted_origin == "":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed: malformed Origin",
        )
    if extracted_origin is not None:
        if extracted_origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed: untrusted Origin",
            )
    elif is_production():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed: Origin header required",
        )

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("x-csrf-token")
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )


def rotate_refresh_token(
    db: Session,
    raw_refresh_token: Optional[str],
) -> Tuple[int, str, str, str]:
    """
    Atomically validate and rotate a refresh token using PostgreSQL row locking.
    Detects token reuse (revoked token presented again) and revokes the entire token family.
    Returns (user_id, new_access_token, new_refresh_token, new_csrf_token).
    """
    if not raw_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    try:
        payload = jwt.decode(
            raw_refresh_token,
            _get_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type", "jti", "fam"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from exc

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token type",
        )

    jti = payload["jti"]
    try:
        record = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_jti == jti)
            .with_for_update()
            .first()
        )
        if record is None or not secrets.compare_digest(
            record.token_hash, _hash_token(raw_refresh_token)
        ):
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token not recognized",
            )

        now = datetime.now(timezone.utc)
        if record.revoked_at is not None:
            # Reuse detected: revoke the entire token family immediately
            db.query(RefreshToken).filter(
                RefreshToken.family_id == record.family_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": now}, synchronize_session=False)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token reuse detected; session revoked",
            )

        expires_at = record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired",
            )

        new_jti = secrets.token_hex(24)
        new_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        new_refresh = _create_refresh_jwt(
            record.user_id,
            jti=new_jti,
            family_id=record.family_id,
            expires_at=new_expires_at,
        )
        new_record = RefreshToken(
            user_id=record.user_id,
            token_jti=new_jti,
            token_hash=_hash_token(new_refresh),
            family_id=record.family_id,
            expires_at=new_expires_at,
        )
        record.revoked_at = now
        record.replaced_by_jti = new_jti
        db.add(new_record)
        db.commit()

        new_access = create_access_token(record.user_id)
        new_csrf = secrets.token_urlsafe(32)
        return record.user_id, new_access, new_refresh, new_csrf
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise


def revoke_refresh_token(db: Session, raw_refresh_token: Optional[str]) -> None:
    """Revoke the refresh token (and its family) on logout."""
    if not raw_refresh_token:
        return
    try:
        payload = jwt.decode(
            raw_refresh_token,
            _get_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_exp": False},
        )
    except jwt.InvalidTokenError:
        return

    jti = payload.get("jti")
    if not jti:
        return

    record = db.query(RefreshToken).filter(RefreshToken.token_jti == jti).first()
    if record is None:
        return

    now = datetime.now(timezone.utc)
    db.query(RefreshToken).filter(
        RefreshToken.family_id == record.family_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)
    db.commit()


def get_client_ip(request: Request) -> str:
    """
    Extract client IP safely.
    Only reads X-Forwarded-For when TRUSTED_PROXY_COUNT > 0 (e.g. 1 behind Azure Container Apps Envoy),
    taking the rightmost proxy-appended entry rather than client-spoofable leftmost entries.
    """
    proxy_count = settings.TRUSTED_PROXY_COUNT
    if proxy_count > 0:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - proxy_count)
                return parts[idx]
    return request.client.host if request.client else "unknown"


def cleanup_expired_rate_limits(db: Session, now: Optional[datetime] = None) -> int:
    """Delete expired rate-limit window rows."""
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS)
    deleted = (
        db.query(AuthRateLimit)
        .filter(AuthRateLimit.window_start <= cutoff)
        .delete(synchronize_session=False)
    )
    return deleted


def enforce_rate_limit(db: Session, scope: str, identifier: str) -> None:
    """
    Atomic PostgreSQL-backed fixed-window rate limiter using INSERT ... ON CONFLICT DO UPDATE.
    Raises HTTP 429 when attempts in the current window exceed AUTH_RATE_LIMIT_MAX_ATTEMPTS.
    """
    max_attempts = settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS
    window_seconds = settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
    if max_attempts <= 0:
        return

    key = f"{scope}:{identifier}"[:255]
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=window_seconds)

    stmt = (
        pg_insert(AuthRateLimit)
        .values(key=key, window_start=now, attempt_count=1)
        .on_conflict_do_update(
            index_elements=[AuthRateLimit.key],
            set_={
                "attempt_count": case(
                    (AuthRateLimit.window_start <= cutoff, 1),
                    else_=AuthRateLimit.attempt_count + 1,
                ),
                "window_start": case(
                    (AuthRateLimit.window_start <= cutoff, now),
                    else_=AuthRateLimit.window_start,
                ),
            },
        )
        .returning(AuthRateLimit.attempt_count, AuthRateLimit.window_start)
    )

    row = db.execute(stmt).fetchone()
    if secrets.randbelow(100) == 0:
        cleanup_expired_rate_limits(db, now=now)
    db.commit()

    attempt_count, window_start = row[0], row[1]
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)

    if attempt_count > max_attempts:
        elapsed = (now - window_start).total_seconds()
        retry_after = max(1, int(window_seconds - elapsed))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
