"""
app/schemas/skill_twin.py  —  Phase 7

Pydantic schemas for the Skill Twin API response.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class DimensionResult(BaseModel):
    """
    One performance dimension result.

    value  : the measured value (None when insufficient evidence)
    status : "available" | "insufficient_evidence" | "not_yet_supported"
    note   : human-readable explanation of what the value means or why it is unavailable
    """
    value:  Optional[float] = None
    status: str
    note:   str


class KnowledgeDimension(BaseModel):
    value:                   Optional[float] = None
    uncertainty:             Optional[float] = None
    alpha:                   float
    beta:                    float
    observed_response_count: int
    status:                  str
    note:                    str


class SkillTwinDimensions(BaseModel):
    knowledge:           KnowledgeDimension
    time_efficiency:     Dict[str, Any]
    error_stability:     Dict[str, Any]
    hint_dependency:     Dict[str, Any]
    retention:           Dict[str, Any]
    pressure_performance:Dict[str, Any]


class SkillTwinEntry(BaseModel):
    skill_id:               int
    skill_name:             str
    skill_category:         Optional[str]
    alpha:                  float
    beta:                   float
    knowledge_estimate:     float
    uncertainty:            float
    observed_response_count:int
    last_updated_at:        Optional[str]
    dimensions:             SkillTwinDimensions

    class Config:
        from_attributes = True


class SkillTwinResponse(BaseModel):
    user_id:    int
    skill_twin: List[Dict[str, Any]]   # raw dicts from service (already serialisable)
