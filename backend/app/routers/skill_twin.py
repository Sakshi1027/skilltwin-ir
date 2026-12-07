"""
app/routers/skill_twin.py  —  Phase 7

Endpoints:
  GET  /skill-twin/{user_id}            → full Skill Twin for a user
  POST /skill-twin/{user_id}/recompute  → recompute from evidence (admin/debug utility)
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.models.user import User
from app.services import skill_twin_service

router = APIRouter(tags=["Skill Twin"])


def _assert_user_exists(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/skill-twin/{user_id}")
def get_skill_twin(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Return the Dynamic Skill Twin for a student.

    Contains one record per skill that has a SkillState row, with:
      - Bayesian knowledge estimate (alpha, beta, K, uncertainty, n)
      - Per-dimension evidence availability
      - Last-updated timestamp

    A student must not access another student's data.
    """
    assert_same_user(caller_id, user_id)
    _assert_user_exists(db, user_id)
    twin = skill_twin_service.get_student_skill_twin(db, user_id=user_id)
    return {"user_id": user_id, "skill_twin": twin}


@router.post("/skill-twin/{user_id}/recompute")
def recompute_skill_twin(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    """
    Recompute all Skill States for a user from their response history.
    Useful for backfill after the Phase 7 migration.
    """
    assert_same_user(caller_id, user_id)
    _assert_user_exists(db, user_id)

    from app.models.skill_state import SkillState
    from app.models.question_skill import QuestionSkill
    from app.models.response import Response
    from app.models.assessment import AssessmentSession

    # Find all skills that have responses for this user OR already have a SkillState
    skill_ids_from_responses = [
        row[0]
        for row in (
            db.query(QuestionSkill.skill_id)
            .join(Response, Response.question_id == QuestionSkill.question_id)
            .join(AssessmentSession, AssessmentSession.id == Response.assessment_session_id)
            .filter(AssessmentSession.user_id == user_id)
            .distinct()
            .all()
        )
    ]
    skill_ids_from_states = [
        row[0]
        for row in db.query(SkillState.skill_id).filter(SkillState.user_id == user_id).all()
    ]
    all_skill_ids = sorted(list(set(skill_ids_from_responses).union(skill_ids_from_states)))

    for skill_id in all_skill_ids:
        skill_twin_service.recompute_skill_state_from_evidence(
            db, user_id=user_id, skill_id=skill_id
        )

    db.commit()
    return {"message": f"Recomputed {len(all_skill_ids)} skill states for user {user_id}"}
