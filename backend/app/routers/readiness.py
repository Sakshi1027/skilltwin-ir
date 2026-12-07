"""
app/routers/readiness.py  —  Phase 15

Readiness Prediction API:
  GET /api/readiness/{user_id}/{role_id} → Explainable role readiness assessment
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.schemas.readiness import ReadinessAssessmentResponse
from app.services import readiness_service


router = APIRouter(prefix="/api/readiness", tags=["Readiness Prediction"])


@router.get("/{user_id}/{role_id}", response_model=ReadinessAssessmentResponse)
def get_role_readiness(
    user_id: int,
    role_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Compute explainable readiness assessment for (user_id, role_id).
    Requires X-User-ID header matching user_id.
    """
    assert_same_user(caller_id, user_id)

    try:
        return readiness_service.assess_role_readiness(db=db, user_id=user_id, role_id=role_id)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
