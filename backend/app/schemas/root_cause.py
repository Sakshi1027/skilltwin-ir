"""
app/schemas/root_cause.py

Phase 9 — Explainable Root Cause Analysis (RCA) Schemas.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class RcaThresholds(BaseModel):
    min_responses: int = 3
    low_knowledge_threshold: float = 0.45
    adequate_knowledge_threshold: float = 0.65
    max_uncertainty: float = 0.20


class PathNode(BaseModel):
    skill_id: int
    skill_name: str


class SkillEvidence(BaseModel):
    skill_id: int
    skill_name: str
    category: Optional[str] = None
    alpha: float
    beta: float
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_response_count: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    classification: str
    status_note: str


class FoundationalGapCandidate(BaseModel):
    skill_id: int
    skill_name: str
    category: Optional[str] = None
    alpha: float
    beta: float
    knowledge_estimate: float
    uncertainty: float
    observed_response_count: int
    correct_count: int
    incorrect_count: int
    path: List[PathNode]
    path_string: str
    explanation: str


class PrerequisiteEvaluation(BaseModel):
    skill_id: int
    skill_name: str
    category: Optional[str] = None
    relationship_type: str = "STRICT_PREREQUISITE"
    alpha: float
    beta: float
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_response_count: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    classification: str
    path: List[PathNode]
    path_string: str
    explanation: str


class RootCauseAnalysisResponse(BaseModel):
    target_skill: SkillEvidence
    overall_status: str
    target_evaluation: str
    possible_foundational_gaps: List[FoundationalGapCandidate] = []
    prerequisites_evaluated: List[PrerequisiteEvaluation] = []
    strict_ancestor_count: int = 0
    thresholds: RcaThresholds
    summary: str
    disclaimer: str = (
        "Root Cause Analysis identifies possible foundational skill gaps based on strict prerequisite "
        "relationships and observed Bayesian performance evidence. A prerequisite relationship indicates "
        "a structural dependency but does not constitute proof of causation. Findings are evidence-based hypotheses."
    )
