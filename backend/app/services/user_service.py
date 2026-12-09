from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.auth_service import hash_password, is_production


def get_user(db: Session, user_id: int):
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, user: UserCreate):
    normalized_email = user.email.strip().lower()
    existing = get_user_by_email(db, email=normalized_email)
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"A user with email '{normalized_email}' already exists.",
        )

    if is_production() and not user.password:
        raise HTTPException(
            status_code=400,
            detail="Password is required in production.",
        )

    password_hash = hash_password(user.password) if user.password else None
    db_user = User(
        name=user.name.strip(),
        email=normalized_email,
        password_hash=password_hash,
    )
    db.add(db_user)
    try:
        db.commit()
        db.refresh(db_user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"A user with email '{user.email}' already exists.",
        )
    return db_user
