from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
from typing import Optional

class UserBase(BaseModel):
    name: str
    email: EmailStr

class UserCreate(UserBase):
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)

class UserRead(UserBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
