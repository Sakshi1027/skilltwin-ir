from pydantic import BaseModel, field_validator
from datetime import datetime
from typing import Optional
from typing import Literal

VALID_EXPERIENCE_LEVELS = {"Beginner", "Intermediate", "Advanced"}


class StudentProfileBase(BaseModel):
    education: Optional[str] = None
    college: Optional[str] = None
    graduation_year: Optional[int] = None
    experience_level: Optional[str] = None

    @field_validator("experience_level")
    @classmethod
    def validate_experience_level(cls, v):
        if v is not None and v not in VALID_EXPERIENCE_LEVELS:
            raise ValueError(
                f"experience_level must be one of: {', '.join(sorted(VALID_EXPERIENCE_LEVELS))}"
            )
        return v

    @field_validator("graduation_year")
    @classmethod
    def validate_graduation_year(cls, v):
        if v is not None and (v < 1900 or v > 2100):
            raise ValueError("graduation_year must be a valid year between 1900 and 2100")
        return v


class StudentProfileCreate(StudentProfileBase):
    user_id: int


class StudentProfileUpdate(StudentProfileBase):
    pass


class StudentProfileRead(StudentProfileBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
