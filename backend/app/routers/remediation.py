"""
app/routers/remediation.py  —  Phase 10

Personalized Remediation Engine API.

Endpoints:
  POST  /api/remediation/plans                      → Generate a new remediation plan
  GET   /api/remediation/plans                      → List student's remediation plans
  GET   /api/remediation/plans/{plan_id}            → Get specific plan with activities
  PATCH /api/remediation/activities/{activity_id}   → Update activity status
  PATCH /api/remediation/plans/{plan_id}/status     → Update plan status
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id, resolve_dev_user_id
from app.models.user import User
from app.models.skill_state import SkillState
from app.schemas.remediation import (
    RemediationPlanCreate,
    RemediationPlanRead,
    RemediationPlanListItem,
    RemediationActivityRead,
    ActivityStatusUpdate,
    PlanStatusUpdate,
)
from app.services import remediation_service

router = APIRouter(prefix="/api/remediation", tags=["Remediation"])


# ---------------------------------------------------------------------------
# Plan CRUD
# ---------------------------------------------------------------------------

@router.post("/plans", response_model=RemediationPlanRead, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: RemediationPlanCreate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """Generate a new personalized remediation plan from RCA evidence."""
    assert_same_user(caller_id, payload.user_id)
    # Validate user
    user = db.query(User).filter(User.id == payload.user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {payload.user_id} not found",
        )

    try:
        plan = remediation_service.generate_remediation_plan(
            db=db,
            user_id=payload.user_id,
            target_skill_id=payload.target_skill_id,
        )
        return _plan_to_response(plan, db)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )


@router.get("/plans", response_model=List[RemediationPlanListItem])
def list_plans(
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """List all remediation plans for a student."""
    # Validate user
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    plans = remediation_service.get_user_plans(db, user_id)
    return [_plan_to_list_item(p, db) for p in plans]


@router.get("/plans/{plan_id}", response_model=RemediationPlanRead)
def get_plan(
    plan_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Get a specific remediation plan with all activities."""
    try:
        plan = remediation_service.get_plan(db, plan_id, user_id)
        return _plan_to_response(plan, db)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        )
    except PermissionError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        )


# ---------------------------------------------------------------------------
# Activity updates
# ---------------------------------------------------------------------------

@router.patch("/activities/{activity_id}", response_model=RemediationActivityRead)
def update_activity(
    activity_id: int,
    payload: ActivityStatusUpdate,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Update the status of a remediation activity."""
    try:
        activity = remediation_service.update_activity_status(
            db=db,
            activity_id=activity_id,
            user_id=user_id,
            new_status=payload.status,
        )
        return _activity_to_response(activity)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )
    except PermissionError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        )


# ---------------------------------------------------------------------------
# Plan status updates
# ---------------------------------------------------------------------------

@router.patch("/plans/{plan_id}/status", response_model=RemediationPlanRead)
def update_plan_status(
    plan_id: int,
    payload: PlanStatusUpdate,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Update the status of a remediation plan."""
    try:
        plan = remediation_service.update_plan_status(
            db=db,
            plan_id=plan_id,
            user_id=user_id,
            new_status=payload.status,
        )
        return _plan_to_response(plan, db)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )
    except PermissionError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        )


# ---------------------------------------------------------------------------
# Response builders
# ---------------------------------------------------------------------------

def _activity_to_response(activity) -> dict:
    """Convert a RemediationActivity ORM object to response dict."""
    skill = activity.skill
    return {
        "id": activity.id,
        "plan_id": activity.plan_id,
        "skill_id": activity.skill_id,
        "skill_name": skill.name if skill else f"Skill {activity.skill_id}",
        "skill_category": skill.category if skill else None,
        "activity_type": activity.activity_type,
        "title": activity.title,
        "topic": activity.topic,
        "description": activity.description,
        "priority": activity.priority,
        "estimated_duration_minutes": activity.estimated_duration_minutes,
        "status": activity.status,
        "order_index": activity.order_index,
        "question_id": activity.question_id,
        "started_at": activity.started_at,
        "completed_at": activity.completed_at,
        "created_at": activity.created_at,
    }


def _plan_to_response(plan, db: Optional[Session] = None) -> dict:
    """Convert a RemediationPlan ORM object to full response dict."""
    target_skill = plan.target_skill
    progress = remediation_service.calculate_plan_progress(plan)

    target_evidence_status = None
    target_diagnostic_message = None

    if db is not None:
        state = (
            db.query(SkillState)
            .filter(SkillState.user_id == plan.user_id, SkillState.skill_id == plan.target_skill_id)
            .first()
        )
        obs = state.observed_response_count if state else 0
        if obs < 3:
            target_evidence_status = "INSUFFICIENT_EVIDENCE"
            skill_name = target_skill.name if target_skill else f"Skill {plan.target_skill_id}"
            target_diagnostic_message = (
                f"Target skill '{skill_name}' currently has insufficient verified response evidence "
                f"({obs} observed response(s), 3 required). It is not classified as weak. "
                "A baseline diagnostic assessment is needed before technical deficiency can be confirmed."
            )
        else:
            k = float(state.knowledge_estimate) if state and state.knowledge_estimate is not None else 0.5
            target_evidence_status = "LOW_OBSERVED_PERFORMANCE" if k < 0.45 else ("ADEQUATE" if k >= 0.65 else "MODERATE")

    return {
        "id": plan.id,
        "user_id": plan.user_id,
        "target_skill_id": plan.target_skill_id,
        "target_skill_name": target_skill.name if target_skill else f"Skill {plan.target_skill_id}",
        "target_skill_category": target_skill.category if target_skill else None,
        "target_evidence_status": target_evidence_status,
        "target_diagnostic_message": target_diagnostic_message,
        "status": plan.status,
        "total_activities": plan.total_activities,
        "completed_activities": plan.completed_activities,
        "estimated_duration_minutes": plan.estimated_duration_minutes,
        "progress_percentage": progress,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
        "activities": [_activity_to_response(a) for a in plan.activities],
    }


def _plan_to_list_item(plan, db: Optional[Session] = None) -> dict:
    """Convert a RemediationPlan ORM object to list-item summary dict."""
    target_skill = plan.target_skill
    progress = remediation_service.calculate_plan_progress(plan)

    target_evidence_status = None
    if db is not None:
        state = (
            db.query(SkillState)
            .filter(SkillState.user_id == plan.user_id, SkillState.skill_id == plan.target_skill_id)
            .first()
        )
        obs = state.observed_response_count if state else 0
        target_evidence_status = "INSUFFICIENT_EVIDENCE" if obs < 3 else "VERIFIED"

    return {
        "id": plan.id,
        "user_id": plan.user_id,
        "target_skill_id": plan.target_skill_id,
        "target_skill_name": target_skill.name if target_skill else f"Skill {plan.target_skill_id}",
        "target_skill_category": target_skill.category if target_skill else None,
        "target_evidence_status": target_evidence_status,
        "status": plan.status,
        "total_activities": plan.total_activities,
        "completed_activities": plan.completed_activities,
        "progress_percentage": progress,
        "estimated_duration_minutes": plan.estimated_duration_minutes,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
    }
