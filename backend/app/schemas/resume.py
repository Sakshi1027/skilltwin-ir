from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class ResumeBase(BaseModel):
    file_name: str

class ResumeCreate(ResumeBase):
    user_id: int
    file_path: str
    raw_text: Optional[str] = None

class ResumeRead(ResumeBase):
    id: int
    user_id: int
    uploaded_at: datetime

    class Config:
        from_attributes = True
