from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.schemas.skill import SkillRead, SkillCreate
from app.services import skill_service
from app.services.question_generation_service import auto_fill_skills_background

router = APIRouter()

@router.get("/skills", response_model=list[SkillRead])
def read_skills(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return skill_service.get_skills(db, skip=skip, limit=limit)

@router.get("/skills/{skill_id}", response_model=SkillRead)
def read_skill(skill_id: int, db: Session = Depends(get_db)):
    db_skill = skill_service.get_skill(db, skill_id=skill_id)
    if db_skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    return db_skill

@router.post("/skills", response_model=SkillRead)
def create_skill(
    skill: SkillCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    created = skill_service.create_skill(db=db, skill=skill)
    if settings.AUTO_GENERATE_ON_SKILL_EVENT and (settings.LLM_PROVIDER or "none").lower().strip() != "none":
        background_tasks.add_task(auto_fill_skills_background, [created.id])
    return created
