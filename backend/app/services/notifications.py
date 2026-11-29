"""Create private in-app notifications for the people involved in an event."""

from sqlalchemy.orm import Session

from ..models import UserNotification


def notify_user(
    db: Session,
    user_id: int | None,
    *,
    title: str,
    message: str,
    notification_type: str,
    report_id: int | None = None,
    claim_id: int | None = None,
    handover_id: int | None = None,
) -> None:
    if user_id is None:
        return
    db.add(
        UserNotification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type,
            related_report_id=report_id,
            related_claim_id=claim_id,
            related_handover_id=handover_id,
        )
    )
