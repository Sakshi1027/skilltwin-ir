from sqlalchemy.orm import Session
from app.models.recommendation import Recommendation

def get_recommendations_by_user(db: Session, user_id: int):
    return db.query(Recommendation).filter(Recommendation.user_id == user_id).all()
