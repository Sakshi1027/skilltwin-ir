from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.dev_identity import assert_same_user, require_dev_user_id
from app.schemas.user import UserRead, UserCreate
from app.schemas.student_role import StudentRoleRead, StudentRoleCreate
from app.schemas.skill_state import SkillStateRead
from app.schemas.recommendation import RecommendationRead
from app.schemas.resume import ResumeRead
from app.schemas.student_skill import UserSkillRead
from app.services import user_service, student_role_service, skill_state_service, recommendation_service, resume_service
from app.services.auth_service import enforce_rate_limit, get_client_ip, is_production, issue_token_pair, set_auth_cookies

router = APIRouter()


@router.get("/users/{user_id}", response_model=UserRead, status_code=status.HTTP_200_OK)
def read_user(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    db_user = user_service.get_user(db, user_id=user_id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    user: UserCreate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if is_production() or user.password:
        enforce_rate_limit(db, "register_ip", get_client_ip(request))
    db_user = user_service.create_user(db=db, user=user)
    if user.password:
        _, refresh_token, csrf_token, _ = issue_token_pair(db, user_id=db_user.id)
        set_auth_cookies(response, refresh_token=refresh_token, csrf_token=csrf_token)
    return db_user


@router.get(
    "/users/{user_id}/roles",
    response_model=list[StudentRoleRead],
    status_code=status.HTTP_200_OK,
)
def read_user_roles(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    return student_role_service.get_student_roles(db, user_id=user_id)


@router.post(
    "/users/{user_id}/roles",
    response_model=StudentRoleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_user_role(
    user_id: int,
    role: StudentRoleCreate,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    # service raises 404 for unknown user or role
    return student_role_service.add_student_role(db, user_id=user_id, student_role=role)


@router.get(
    "/users/{user_id}/skill-states",
    response_model=list[SkillStateRead],
    status_code=status.HTTP_200_OK,
)
def read_user_skill_states(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    return skill_state_service.get_skill_states_by_user(db, user_id=user_id)


@router.get(
    "/users/{user_id}/skill-states/{skill_id}",
    response_model=SkillStateRead,
    status_code=status.HTTP_200_OK,
)
def read_user_skill_state(
    user_id: int,
    skill_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    db_state = skill_state_service.get_skill_state(db, user_id=user_id, skill_id=skill_id)
    if db_state is None:
        raise HTTPException(status_code=404, detail="Skill state not found")
    return db_state


@router.get(
    "/users/{user_id}/recommendations",
    response_model=list[RecommendationRead],
    status_code=status.HTTP_200_OK,
)
def read_user_recommendations(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    return recommendation_service.get_recommendations_by_user(db, user_id=user_id)

@router.get(
    "/users/{user_id}/resumes",
    response_model=list[ResumeRead],
    status_code=status.HTTP_200_OK,
)
def read_user_resumes(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    return resume_service.get_user_resumes(db, user_id=user_id)

@router.get(
    "/users/{user_id}/skills",
    response_model=list[UserSkillRead],
    status_code=status.HTTP_200_OK,
)
def read_user_skills(
    user_id: int,
    caller_id: int = Depends(require_dev_user_id),
    db: Session = Depends(get_db),
):
    assert_same_user(caller_id, user_id)
    student_skills = resume_service.get_user_skills(db, user_id=user_id)
    
    # We need to map StudentSkill to UserSkillRead
    # which requires joining with Skill to get skill_name
    from app.models.skill import Skill
    
    results = []
    for ss in student_skills:
        skill = db.query(Skill).filter(Skill.id == ss.skill_id).first()
        if skill:
            results.append({
                "skill_id": ss.skill_id,
                "skill_name": skill.name,
                "source": ss.source
            })
            
    return results
