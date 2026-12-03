"""Private in-app notifications for the signed-in account."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import User, UserNotification, current_time
from ..schemas import UserNotificationRead

router = APIRouter(prefix="/api/notifications", tags=["in-app notifications"])


@router.get("", response_model=list[UserNotificationRead])
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(UserNotification).where(UserNotification.user_id == user.id, UserNotification.is_hidden.is_(False)).order_by(UserNotification.created_at.desc()).limit(100)).all()


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    return {"count": db.scalar(select(func.count(UserNotification.id)).where(UserNotification.user_id == user.id, UserNotification.is_hidden.is_(False), UserNotification.is_read.is_(False))) or 0}


@router.patch("/{notification_id}/read", response_model=UserNotificationRead)
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification = db.scalar(select(UserNotification).where(UserNotification.id == notification_id, UserNotification.user_id == user.id, UserNotification.is_hidden.is_(False)))
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = current_time()
        db.commit()
        db.refresh(notification)
    return notification


@router.post("/read-all")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    notifications = db.scalars(select(UserNotification).where(UserNotification.user_id == user.id, UserNotification.is_hidden.is_(False), UserNotification.is_read.is_(False))).all()
    now = current_time()
    for notification in notifications:
        notification.is_read = True
        notification.read_at = now
    db.commit()
    return {"updated": len(notifications)}
