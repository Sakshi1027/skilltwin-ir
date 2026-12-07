from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.role import RoleRead, RoleCreate
from app.services import role_service

router = APIRouter()

@router.get("/roles", response_model=list[RoleRead])
def read_roles(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return role_service.get_roles(db, skip=skip, limit=limit)

@router.get("/roles/{role_id}", response_model=RoleRead)
def read_role(role_id: int, db: Session = Depends(get_db)):
    db_role = role_service.get_role(db, role_id=role_id)
    if db_role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return db_role

@router.post("/roles", response_model=RoleRead)
def create_role(role: RoleCreate, db: Session = Depends(get_db)):
    return role_service.create_role(db=db, role=role)
