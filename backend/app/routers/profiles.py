from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.schemas.student_profile import StudentProfileRead, StudentProfileCreate, StudentProfileUpdate
from app.services import profile_service

router = APIRouter()


@router.get(
    "/profiles/{user_id}",
    response_model=StudentProfileRead,
    status_code=status.HTTP_200_OK,
)
def read_profile(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    db_profile = profile_service.get_profile_by_user(db, user_id=user_id)
    if db_profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return db_profile


@router.post(
    "/profiles",
    response_model=StudentProfileRead,
    status_code=status.HTTP_201_CREATED,
)
def create_profile(
    profile: StudentProfileCreate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, profile.user_id)
    # service raises 404 if user doesn't exist, 409 on duplicate
    return profile_service.create_profile(db=db, profile=profile)


@router.put(
    "/profiles/{user_id}",
    response_model=StudentProfileRead,
    status_code=status.HTTP_200_OK,
)
def update_profile(
    user_id: int,
    profile: StudentProfileUpdate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    db_profile = profile_service.update_profile(db=db, user_id=user_id, profile=profile)
    if db_profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return db_profile
