from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class SkillStateBase(BaseModel):
    skill_id: int
    mastery: float = 0.0
    time_efficiency: float = 0.0
    error_stability: float = 0.0
    hint_dependency: float = 0.0
    retention: float = 0.0
    pressure_performance: float = 0.0

class SkillStateCreate(SkillStateBase):
    pass

class SkillStateRead(SkillStateBase):
    id: int
    user_id: int
    updated_at: datetime

    class Config:
        from_attributes = True
