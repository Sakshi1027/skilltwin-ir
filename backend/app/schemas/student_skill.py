from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class StudentSkillBase(BaseModel):
    skill_id: int
    source: str

class StudentSkillCreate(StudentSkillBase):
    pass

class StudentSkillRead(StudentSkillBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class UserSkillRead(BaseModel):
    skill_id: int
    skill_name: str
    source: str
