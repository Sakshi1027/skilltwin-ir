from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from typing import List
from app.config import settings
from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.schemas.resume import ResumeRead
from app.services import resume_service
from app.services.question_generation_service import auto_fill_skills_background

router = APIRouter(
    prefix="/resumes",
    tags=["resumes"]
)

@router.post("/", response_model=ResumeRead, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    background_tasks: BackgroundTasks,
    user_id: int = Form(...),
    file: UploadFile = File(...),
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db)
):
    """
    Upload a resume file (PDF or DOCX), extract text, extract skills, and save to database.
    Automatically triggers background LLM question generation for any extracted skills
    that have fewer than AUTO_GENERATE_MIN_QUESTIONS questions.
    """
    assert_same_user(caller_id, user_id)
    resume_record = await resume_service.process_resume_upload(db, user_id, file)
    if settings.AUTO_GENERATE_ON_SKILL_EVENT and (settings.LLM_PROVIDER or "none").lower().strip() != "none":
        user_skills = resume_service.get_user_skills(db, user_id)
        skill_ids = [s.skill_id for s in user_skills]
        if skill_ids:
            background_tasks.add_task(auto_fill_skills_background, skill_ids)
    return resume_record

@router.get("/{resume_id}", response_model=ResumeRead)
def get_resume(
    resume_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Get a specific resume record by ID.
    """
    db_resume = resume_service.get_resume(db, resume_id)
    if not db_resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    assert_same_user(caller_id, db_resume.user_id)
    return db_resume

@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Delete a resume by ID and resync user skills.
    """
    db_resume = resume_service.get_resume(db, resume_id)
    if not db_resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    assert_same_user(caller_id, db_resume.user_id)
    success = resume_service.delete_resume(db, resume_id)
    if not success:
        raise HTTPException(status_code=404, detail="Resume not found")
    return None
