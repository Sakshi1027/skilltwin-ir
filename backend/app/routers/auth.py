from typing import Optional
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.user import UserCreate, UserRead
from app.services import user_service
from app.services.auth_service import (
    _allowed_origins_set,
    _cookie_settings,
    clear_auth_cookies,
    enforce_rate_limit,
    get_client_ip,
    is_production,
    issue_token_pair,
    revoke_refresh_token,
    rotate_refresh_token,
    set_auth_cookies,
    verify_csrf,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: Optional[str] = None


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class AuthSessionResponse(UserRead):
    access_token: str
    csrf_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    enforce_rate_limit(db, "register_ip", ip)

    user = user_service.create_user(
        db,
        UserCreate(name=payload.name, email=payload.email, password=payload.password),
    )
    access_token, refresh_token, csrf_token, _ = issue_token_pair(db, user_id=user.id)
    set_auth_cookies(response, refresh_token=refresh_token, csrf_token=csrf_token)

    return AuthSessionResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        created_at=user.created_at,
        access_token=access_token,
        csrf_token=csrf_token,
    )


@router.post("/login", response_model=AuthSessionResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.strip().lower()
    ip = get_client_ip(request)
    enforce_rate_limit(db, "login_ip", ip)
    enforce_rate_limit(db, "login_email", normalized_email)

    user = user_service.get_user_by_email(db, email=normalized_email)
    if user is None:
        if not is_production() and payload.password is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with that email address.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if is_production() or user.password_hash is not None:
        if not payload.password or not user.password_hash:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not verify_password(user.password_hash, payload.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

    access_token, refresh_token, csrf_token, _ = issue_token_pair(db, user_id=user.id)
    set_auth_cookies(response, refresh_token=refresh_token, csrf_token=csrf_token)

    return AuthSessionResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        created_at=user.created_at,
        access_token=access_token,
        csrf_token=csrf_token,
    )


@router.post("/refresh", response_model=AuthSessionResponse, status_code=status.HTTP_200_OK)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(db, "refresh_ip", get_client_ip(request))
    verify_csrf(request)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    user_id, access_token, new_refresh, new_csrf = rotate_refresh_token(db, raw_refresh)

    user = user_service.get_user(db, user_id=user_id)
    if user is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    set_auth_cookies(response, refresh_token=new_refresh, csrf_token=new_csrf)
    return AuthSessionResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        created_at=user.created_at,
        access_token=access_token,
        csrf_token=new_csrf,
    )


@router.get("/csrf", status_code=status.HTTP_200_OK)
def get_csrf_token(request: Request, response: Response):
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in _allowed_origins_set():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted Origin",
        )
    token = request.cookies.get(settings.CSRF_COOKIE_NAME) or secrets.token_urlsafe(32)
    secure, samesite = _cookie_settings()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/auth",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )
    return {"csrf_token": token}


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    verify_csrf(request)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    revoke_refresh_token(db, raw_refresh)
    clear_auth_cookies(response)
    return {"detail": "Logged out"}
