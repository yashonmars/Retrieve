"""Read-only recognition badge information for the signed-in campus user."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import User, UserRecognition
from ..schemas import UserRecognitionRead

router = APIRouter(prefix="/api/recognition", tags=["recognition"])

BADGES = [
    {"badge_key": "HELPFUL_FINDER", "name": "Helpful Finder", "description": "Earned after one of your Found reports leads to a verified return."},
    {"badge_key": "CAMPUS_CONTRIBUTOR", "name": "Campus Contributor", "description": "Earned after three of your Found reports lead to verified returns."},
]


@router.get("/badges")
def badge_catalog() -> list[dict[str, str]]:
    return BADGES


@router.get("/me", response_model=list[UserRecognitionRead])
def my_recognition(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    earned = db.scalars(select(UserRecognition).where(UserRecognition.user_id == user.id).order_by(UserRecognition.awarded_at.desc())).all()
    descriptions = {badge["badge_key"]: badge for badge in BADGES}
    return [{"badge_key": row.badge_key, "title": descriptions[row.badge_key]["name"], "description": descriptions[row.badge_key]["description"], "awarded_at": row.awarded_at} for row in earned]
