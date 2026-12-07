from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.student_role import StudentRole
from app.models.role import Role
from app.models.user import User
from app.schemas.student_role import StudentRoleCreate


def get_student_roles(db: Session, user_id: int):
    return db.query(StudentRole).filter(StudentRole.user_id == user_id).all()


def get_active_student_role(db: Session, user_id: int):
    return (
        db.query(StudentRole)
        .filter(StudentRole.user_id == user_id, StudentRole.is_active == True)
        .first()
    )


def add_student_role(db: Session, user_id: int, student_role: StudentRoleCreate):
    # Validate user exists
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User with id {user_id} not found.")

    # Validate role exists
    role = db.query(Role).filter(Role.id == student_role.role_id).first()
    if not role:
        raise HTTPException(
            status_code=404, detail=f"Role with id {student_role.role_id} not found."
        )

    # Deactivate any currently active role for this student
    # This ensures only one active target role at a time
    existing_active = (
        db.query(StudentRole)
        .filter(StudentRole.user_id == user_id, StudentRole.is_active == True)
        .all()
    )
    for existing in existing_active:
        existing.is_active = False

    db_student_role = StudentRole(
        user_id=user_id,
        role_id=student_role.role_id,
        is_active=True,
    )
    db.add(db_student_role)
    db.commit()
    db.refresh(db_student_role)
    return db_student_role
