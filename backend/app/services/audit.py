"""Small helpers for writing privacy-conscious platform activity records."""

from sqlalchemy.orm import Session

from ..models import ActivityLog


def record_activity(
    db: Session,
    *,
    actor_user_id: int | None,
    event_type: str,
    summary: str,
    target_type: str | None = None,
    target_id: int | None = None,
) -> None:
    """Queue a short event description; the caller commits it with its main change."""
    db.add(
        ActivityLog(
            actor_user_id=actor_user_id,
            event_type=event_type,
            summary=summary,
            target_type=target_type,
            target_id=target_id,
        )
    )
