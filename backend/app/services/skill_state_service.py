from sqlalchemy.orm import Session
from app.models.skill_state import SkillState
from app.schemas.skill_state import SkillStateCreate

def get_skill_states_by_user(db: Session, user_id: int):
    return db.query(SkillState).filter(SkillState.user_id == user_id).all()

def get_skill_state(db: Session, user_id: int, skill_id: int):
    return db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == skill_id).first()
