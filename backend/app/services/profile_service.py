from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.schemas.student_profile import StudentProfileCreate, StudentProfileUpdate


def get_profile_by_user(db: Session, user_id: int):
    return db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()


def create_profile(db: Session, profile: StudentProfileCreate):
    # Validate that the referenced user exists
    user = db.query(User).filter(User.id == profile.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User with id {profile.user_id} not found.")

    # Prevent duplicate profiles for the same user
    existing = get_profile_by_user(db, user_id=profile.user_id)
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"A profile for user {profile.user_id} already exists.",
        )

    db_profile = StudentProfile(**profile.model_dump())
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)
    return db_profile


def update_profile(db: Session, user_id: int, profile: StudentProfileUpdate):
    db_profile = get_profile_by_user(db, user_id)
    if not db_profile:
        return None
    for key, value in profile.model_dump(exclude_unset=True).items():
        setattr(db_profile, key, value)
    db.commit()
    db.refresh(db_profile)
    return db_profile
