"""
app/schemas/skill_dependency.py

Pydantic schemas for Phase 8 Directed Skill Dependency Graph.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class SkillDependencyRead(BaseModel):
    id: int
    prerequisite_skill_id: int
    dependent_skill_id: int
    relationship_type: str = "prerequisite"
    importance: float = 1.0
    description: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SkillNode(BaseModel):
    id: int
    name: str
    category: Optional[str] = None
    prerequisite_ids: List[int] = []
    dependent_ids: List[int] = []

    class Config:
        from_attributes = True


class SkillDependencyGraphResponse(BaseModel):
    nodes: List[SkillNode]
    edges: List[SkillDependencyRead]
    total_nodes: int
    total_edges: int


class StudentSkillNode(BaseModel):
    skill_id: int
    skill_name: str
    category: Optional[str] = None
    direct_prerequisite_ids: List[int] = []
    direct_dependent_ids: List[int] = []
    knowledge_estimate: Optional[float] = None
    uncertainty: Optional[float] = None
    observed_response_count: int = 0
    evidence_status: str = "insufficient_evidence"

    class Config:
        from_attributes = True


class StudentSkillGraphResponse(BaseModel):
    user_id: int
    nodes: List[StudentSkillNode]
    edges: List[SkillDependencyRead]
    total_nodes: int
    total_edges: int


class GraphValidationResponse(BaseModel):
    is_valid: bool
    is_dag: bool
    has_cycles: bool
    cycles: List[List[int]] = []
    node_count: int
    edge_count: int
    strict_edges_count: int = 0
    recommended_edges_count: int = 0
    related_edges_count: int = 0
    self_loops: List[Dict[str, Any]] = []
    invalid_edges: List[Dict[str, Any]] = []
    duplicate_edges: List[Dict[str, Any]] = []
    validation_errors: List[str] = []
    topological_order: List[Dict[str, Any]] = []
