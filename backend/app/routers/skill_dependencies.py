"""
app/routers/skill_dependencies.py

Phase 8 — Directed Skill Dependency Graph API.

Endpoints:
  GET /skill-dependencies                        -> All graph nodes and edges
  GET /skill-dependencies/validate               -> Validation status (DAG, cycles, topological order)
  GET /skill-dependencies/{skill_id}/prerequisites-> Direct prerequisites for a skill
  GET /skill-dependencies/{skill_id}/dependents  -> Direct dependents for a skill
  GET /skill-dependencies/{skill_id}/ancestors   -> All upstream transitive prerequisites
  GET /skill-dependencies/{skill_id}/descendants -> All downstream transitive dependents
  GET /skill-dependencies/student/{user_id}      -> Graph combined with student's Skill Twin evidence
"""

from typing import List, Optional
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.models.skill import Skill
from app.models.user import User
from app.models.skill_state import SkillState
from app.schemas.skill import SkillRead
from app.schemas.skill_dependency import (
    SkillDependencyRead,
    SkillNode,
    SkillDependencyGraphResponse,
    StudentSkillNode,
    StudentSkillGraphResponse,
    GraphValidationResponse,
)
from app.services import skill_dependency_service

router = APIRouter(prefix="/skill-dependencies", tags=["Skill Dependencies"])


def _assert_skill_exists(db: Session, skill_id: int) -> Skill:
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill with ID {skill_id} not found",
        )
    return skill


def _assert_user_exists(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )
    return user


@router.get("", response_model=SkillDependencyGraphResponse)
def get_skill_dependency_graph(
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type (STRICT_PREREQUISITE, RECOMMENDED_FOUNDATION, RELATED_SKILL)"),
    strict_only: bool = Query(False, description="Filter exclusively for strict prerequisites"),
    db: Session = Depends(get_db),
):
    """Retrieve all nodes and directed prerequisite edges in the skill graph."""
    skills = db.query(Skill).order_by(Skill.name.asc()).all()
    edges = skill_dependency_service.get_all_dependencies(
        db, relationship_type=relationship_type, strict_only=strict_only
    )

    # Build adjacency maps for node-level prerequisite/dependent lists
    prereq_map = defaultdict(list)
    dep_map = defaultdict(list)

    for e in edges:
        prereq_map[e.dependent_skill_id].append(e.prerequisite_skill_id)
        dep_map[e.prerequisite_skill_id].append(e.dependent_skill_id)

    nodes = [
        SkillNode(
            id=s.id,
            name=s.name,
            category=s.category,
            prerequisite_ids=sorted(prereq_map.get(s.id, [])),
            dependent_ids=sorted(dep_map.get(s.id, [])),
        )
        for s in skills
    ]

    return SkillDependencyGraphResponse(
        nodes=nodes,
        edges=[SkillDependencyRead.model_validate(e) for e in edges],
        total_nodes=len(nodes),
        total_edges=len(edges),
    )


@router.get("/validate", response_model=GraphValidationResponse)
def validate_graph(
    relationship_type: Optional[str] = Query(None, description="Optional relationship filter to validate"),
    strict_only: bool = Query(False, description="Validate strict prerequisite subgraph only"),
    db: Session = Depends(get_db),
):
    """Verify graph consistency, DAG acyclicity, and topological ordering."""
    result = skill_dependency_service.validate_dependency_graph(
        db, relationship_type=relationship_type, strict_only=strict_only
    )
    return GraphValidationResponse(**result)


@router.get("/student/{user_id}", response_model=StudentSkillGraphResponse)
def get_student_skill_graph(
    user_id: int,
    relationship_type: Optional[str] = Query(None, description="Filter edges by relationship type"),
    strict_only: bool = Query(False, description="Filter edges exclusively for strict prerequisites"),
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Retrieve the full skill dependency graph combined with the student's
    existing Skill Twin evidence.
    
    Verifies user ownership against X-User-ID and checks user exists.
    Does NOT modify or artificially adjust Bayesian estimates.
    """
    assert_same_user(caller_id, user_id)
    _assert_user_exists(db, user_id)

    skills = db.query(Skill).order_by(Skill.name.asc()).all()
    edges = skill_dependency_service.get_all_dependencies(
        db, relationship_type=relationship_type, strict_only=strict_only
    )

    # Fetch existing skill states for this student
    states = (
        db.query(SkillState)
        .filter(SkillState.user_id == user_id)
        .all()
    )
    state_map = {st.skill_id: st for st in states}

    prereq_map = defaultdict(list)
    dep_map = defaultdict(list)

    for e in edges:
        prereq_map[e.dependent_skill_id].append(e.prerequisite_skill_id)
        dep_map[e.prerequisite_skill_id].append(e.dependent_skill_id)

    nodes = []
    for s in skills:
        st = state_map.get(s.id)
        if st is not None:
            n_obs = st.observed_response_count
            k_est = float(st.knowledge_estimate) if st.knowledge_estimate is not None else None
            unc = float(st.uncertainty) if st.uncertainty is not None else None
            status_str = "available" if n_obs > 0 else "insufficient_evidence"
        else:
            n_obs = 0
            k_est = None
            unc = None
            status_str = "no_state"

        nodes.append(
            StudentSkillNode(
                skill_id=s.id,
                skill_name=s.name,
                category=s.category,
                direct_prerequisite_ids=sorted(prereq_map.get(s.id, [])),
                direct_dependent_ids=sorted(dep_map.get(s.id, [])),
                knowledge_estimate=round(k_est, 4) if k_est is not None else None,
                uncertainty=round(unc, 4) if unc is not None else None,
                observed_response_count=n_obs,
                evidence_status=status_str,
            )
        )

    return StudentSkillGraphResponse(
        user_id=user_id,
        nodes=nodes,
        edges=[SkillDependencyRead.model_validate(e) for e in edges],
        total_nodes=len(nodes),
        total_edges=len(edges),
    )


@router.get("/{skill_id}/prerequisites", response_model=List[SkillRead])
def get_skill_prerequisites(
    skill_id: int,
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    strict_only: bool = Query(False, description="Filter for strict prerequisites only"),
    db: Session = Depends(get_db),
):
    """Retrieve direct prerequisite skills for a specific skill."""
    _assert_skill_exists(db, skill_id)
    return skill_dependency_service.get_prerequisites(
        db, skill_id=skill_id, relationship_type=relationship_type, strict_only=strict_only
    )


@router.get("/{skill_id}/dependents", response_model=List[SkillRead])
def get_skill_dependents(
    skill_id: int,
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    strict_only: bool = Query(False, description="Filter for strict dependents only"),
    db: Session = Depends(get_db),
):
    """Retrieve direct dependent skills for a specific skill."""
    _assert_skill_exists(db, skill_id)
    return skill_dependency_service.get_dependents(
        db, skill_id=skill_id, relationship_type=relationship_type, strict_only=strict_only
    )


@router.get("/{skill_id}/ancestors", response_model=List[SkillRead])
def get_skill_ancestors(
    skill_id: int,
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    strict_only: bool = Query(False, description="Filter for strict ancestors only"),
    db: Session = Depends(get_db),
):
    """Retrieve all upstream prerequisite ancestors for a specific skill."""
    _assert_skill_exists(db, skill_id)
    return skill_dependency_service.get_ancestors(
        db, skill_id=skill_id, relationship_type=relationship_type, strict_only=strict_only
    )


@router.get("/{skill_id}/descendants", response_model=List[SkillRead])
def get_skill_descendants(
    skill_id: int,
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    strict_only: bool = Query(False, description="Filter for strict descendants only"),
    db: Session = Depends(get_db),
):
    """Retrieve all downstream dependent skills for a specific skill."""
    _assert_skill_exists(db, skill_id)
    return skill_dependency_service.get_descendants(
        db, skill_id=skill_id, relationship_type=relationship_type, strict_only=strict_only
    )
