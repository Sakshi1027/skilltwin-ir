"""
app/routers/root_cause.py

Phase 9 — Explainable Root Cause Analysis (RCA) API.

Endpoints:
  GET /root-cause/{target_skill_id}      -> Execute explainable RCA for target skill
  GET /api/root-cause/{target_skill_id}  -> Alias endpoint
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.dev_identity import resolve_dev_user_id
from app.models.user import User
from app.models.skill import Skill
from app.schemas.root_cause import (
    RcaThresholds,
    RootCauseAnalysisResponse,
)
from app.services import root_cause_service

router = APIRouter(tags=["Root Cause Analysis"])


@router.get("/root-cause/{target_skill_id}", response_model=RootCauseAnalysisResponse)
@router.get("/api/root-cause/{target_skill_id}", response_model=RootCauseAnalysisResponse)
def get_root_cause_analysis(
    target_skill_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    min_responses: Optional[int] = Query(None, description="Custom min responses threshold"),
    low_knowledge_threshold: Optional[float] = Query(None, description="Custom low knowledge threshold"),
    adequate_knowledge_threshold: Optional[float] = Query(None, description="Custom adequate knowledge threshold"),
    max_uncertainty: Optional[float] = Query(None, description="Custom max uncertainty threshold"),
    db: Session = Depends(get_db),
):
    """
    Perform an explainable Root Cause Analysis for a target skill.
    
    Identifies possible foundational skill gaps from strict prerequisite ancestors
    having low observed performance.
    """
    # 1. Ownership & existence validation
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    skill = db.query(Skill).filter(Skill.id == target_skill_id).first()
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target skill with ID {target_skill_id} not found",
        )

    # 2. Build configurable thresholds
    thresholds = RcaThresholds()
    if min_responses is not None:
        thresholds.min_responses = min_responses
    if low_knowledge_threshold is not None:
        thresholds.low_knowledge_threshold = low_knowledge_threshold
    if adequate_knowledge_threshold is not None:
        thresholds.adequate_knowledge_threshold = adequate_knowledge_threshold
    if max_uncertainty is not None:
        thresholds.max_uncertainty = max_uncertainty

    # 3. Execute analysis
    try:
        report = root_cause_service.run_root_cause_analysis(
            db=db,
            user_id=user_id,
            target_skill_id=target_skill_id,
            thresholds=thresholds,
        )
        return report
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )
