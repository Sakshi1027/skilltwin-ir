from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class StudentRoleBase(BaseModel):
    role_id: int
    is_active: bool = True

class StudentRoleCreate(StudentRoleBase):
    pass

class StudentRoleRead(StudentRoleBase):
    id: int
    user_id: int
    selected_at: datetime

    class Config:
        from_attributes = True
