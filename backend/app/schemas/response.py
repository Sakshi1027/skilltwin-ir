"""
app/schemas/response.py

Phase 7: added is_answered (optional in create; defaults True; server sets final value)
         and skill_twin_processed (read-only; not in create schema).
"""
from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class ResponseBase(BaseModel):
    question_id:           int
    is_correct:            Optional[bool]  = None
    response_time_seconds: int             = 10
    attempts:              int   = 1
    hints_used:            int   = 0
    answer_text:           Optional[str]   = None
    error_type:            Optional[str]   = None
    confidence:            Optional[float] = None
    # is_answered is derived server-side from answer_text; clients may also
    # set it explicitly (e.g., to False for an explicit skip).
    is_answered:           Optional[bool]  = None


class ResponseCreate(ResponseBase):
    pass


class ResponseRead(ResponseBase):
    id:                    int
    assessment_session_id: int
    submitted_at:          datetime
    is_answered:           bool   # always present in reads
    is_correct:            Optional[bool] = None
    skill_twin_processed:  bool   # idempotency flag (read-only)

    class Config:
        from_attributes = True
