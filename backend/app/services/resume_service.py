import os
import uuid
import fitz  # PyMuPDF
import docx
from fastapi import UploadFile, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from app.models.user import User
from app.models.resume import Resume
from app.models.student_skill import StudentSkill
from app.utils.text_processing import clean_resume_text
from app.services.skill_extraction_service import extract_skills_from_text

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
ALLOWED_MIME_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"
}
UPLOAD_DIR = os.path.join("uploads", "resumes")

# Ensure upload directory exists
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Text Extraction
# ---------------------------------------------------------------------------
def extract_pdf_text(file_path: str) -> str:
    try:
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text()
        return text
    except Exception as e:
        print(f"Failed to extract PDF text: {e}")
        return ""

def extract_docx_text(file_path: str) -> str:
    try:
        doc = docx.Document(file_path)
        text = "\n".join([para.text for para in doc.paragraphs])
        # Also extract table text
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += "\n" + cell.text
        return text
    except Exception as e:
        print(f"Failed to extract DOCX text: {e}")
        return ""

# ---------------------------------------------------------------------------
# Main Service Logic
# ---------------------------------------------------------------------------
def get_user_resumes(db: Session, user_id: int):
    return db.query(Resume).filter(Resume.user_id == user_id).all()

def get_resume(db: Session, resume_id: int):
    return db.query(Resume).filter(Resume.id == resume_id).first()

def delete_resume(db: Session, resume_id: int):
    db_resume = get_resume(db, resume_id)
    if not db_resume:
        return False
        
    user_id = db_resume.user_id
    
    # 1. Delete physical file
    if os.path.exists(db_resume.file_path):
        try:
            os.remove(db_resume.file_path)
        except OSError:
            pass
            
    # 2. Delete DB record
    db.delete(db_resume)
    
    # 3. Drop all resume skills for this user
    db.query(StudentSkill).filter(
        StudentSkill.user_id == user_id, 
        StudentSkill.source == "resume"
    ).delete()
    db.commit()
    
    # 4. Re-extract skills from all remaining resumes
    remaining_resumes = db.query(Resume).filter(Resume.user_id == user_id).all()
    added_skill_ids = set()
    
    for r in remaining_resumes:
        cleaned_text = clean_resume_text(r.raw_text)
        extracted = extract_skills_from_text(db, cleaned_text)
        for skill in extracted:
            if skill.id not in added_skill_ids:
                existing = db.query(StudentSkill).filter(
                    StudentSkill.user_id == user_id, 
                    StudentSkill.skill_id == skill.id
                ).first()
                if not existing:
                    db.add(StudentSkill(
                        user_id=user_id,
                        skill_id=skill.id,
                        source="resume"
                    ))
                    added_skill_ids.add(skill.id)
    
    db.commit()
    return True

def get_user_skills(db: Session, user_id: int):
    return db.query(StudentSkill).filter(StudentSkill.user_id == user_id, StudentSkill.source == 'resume').all()

async def process_resume_upload(db: Session, user_id: int, file: UploadFile):
    # 1. Validate user
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User with id {user_id} not found.")

    # 2. Validate file type
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported file type. Only PDF and DOCX are allowed.")
        
    ext = ALLOWED_MIME_TYPES[file.content_type]
    
    # Check filename extension just to be safe
    if not file.filename.lower().endswith(ext):
        raise HTTPException(status_code=400, detail=f"File extension must match its content type ({ext}).")

    # 3. Validate file size (read content into memory)
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File too large. Maximum size is 5 MB.")
        
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="File is empty.")

    # 4. Save file locally with unique name
    unique_filename = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    # Sanitize filename (basic)
    unique_filename = "".join(c for c in unique_filename if c.isalnum() or c in "._-")
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    with open(file_path, "wb") as f:
        f.write(content)

    # 5. Extract text
    raw_text = ""
    if ext == ".pdf":
        raw_text = extract_pdf_text(file_path)
    elif ext == ".docx":
        raw_text = extract_docx_text(file_path)

    if not raw_text.strip():
        # Keep the file but inform the user
        raise HTTPException(status_code=400, detail="Could not extract any text from the document. Scanned images are not supported.")

    # 6. Create Resume record
    db_resume = Resume(
        user_id=user_id,
        file_name=file.filename,
        file_path=file_path,
        raw_text=raw_text
    )
    db.add(db_resume)
    db.commit()
    db.refresh(db_resume)

    # 7. Clean text & extract skills
    cleaned_text = clean_resume_text(raw_text)
    extracted_skills = extract_skills_from_text(db, cleaned_text)

    # 8. Persist StudentSkill records
    for skill in extracted_skills:
        existing_student_skill = db.query(StudentSkill).filter(
            StudentSkill.user_id == user_id, 
            StudentSkill.skill_id == skill.id
        ).first()
        
        if not existing_student_skill:
            new_student_skill = StudentSkill(
                user_id=user_id,
                skill_id=skill.id,
                source="resume"
            )
            db.add(new_student_skill)
            
    db.commit()
    
    return db_resume
