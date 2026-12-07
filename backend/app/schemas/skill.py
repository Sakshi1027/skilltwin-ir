from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class SkillBase(BaseModel):
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    parent_skill_id: Optional[int] = None

class SkillCreate(SkillBase):
    pass

class SkillRead(SkillBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
