"""Respect account notification preferences and send optional safe email notices."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging

from sqlalchemy import event, select
from sqlalchemy.orm import Session as ORMSession

from ..models import NotificationPreference, User, UserNotification, current_time
from .email import get_smtp_settings, send_notification_email

logger = logging.getLogger(__name__)
_email_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="retrieve-notice")


def _preference_group(notification_type: str) -> str:
    if notification_type == "POSSIBLE_MATCH":
        return "matches"
    if notification_type.startswith("CLAIM_") or notification_type == "REPORT_STATUS_UPDATED":
        return "claims"
    if notification_type.startswith("HANDOVER_"):
        return "handovers"
    if notification_type in {"ITEM_RETURNED", "RECOGNITION_AWARDED"}:
        return "recovery"
    return "claims"


def _deliver_generic_email(recipient: str, notification_type: str) -> None:
    try:
        send_notification_email(get_smtp_settings(), recipient, notification_type)
    except Exception:  # pylint: disable=broad-exception-caught
        # Mail is optional and must never break a report, claim, or handover action.
        logger.info("Optional Retrieve notification email could not be sent.")


@event.listens_for(ORMSession, "after_commit")
def _dispatch_notification_emails(session: ORMSession) -> None:
    deliveries = session.info.pop("retrieve_notification_emails", [])
    for recipient, notification_type in deliveries:
        try:
            _email_executor.submit(_deliver_generic_email, recipient, notification_type)
        except Exception:  # pylint: disable=broad-exception-caught
            # Even a worker shutdown during application teardown cannot break
            # the report/claim/handover that has already committed.
            logger.info("Optional Retrieve notification email could not be queued.")


def notify_user(
    db: ORMSession,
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
    group = _preference_group(notification_type)
    preferences = db.get(NotificationPreference, user_id)
    cutoff = current_time() - timedelta(minutes=10)
    duplicate = db.scalar(select(UserNotification.id).where(
        UserNotification.user_id == user_id,
        UserNotification.notification_type == notification_type,
        UserNotification.related_report_id == report_id,
        UserNotification.related_claim_id == claim_id,
        UserNotification.related_handover_id == handover_id,
        UserNotification.created_at >= cutoff,
    ).limit(1))
    if duplicate is None:
        db.add(UserNotification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type,
            related_report_id=report_id,
            related_claim_id=claim_id,
            related_handover_id=handover_id,
            is_hidden=preferences is not None and not getattr(preferences, f"in_app_{group}", True),
        ))
    if duplicate is None and preferences is not None and getattr(preferences, f"email_{group}", False):
        recipient = db.scalar(select(User.email).where(User.id == user_id))
        if recipient:
            session_queue = db.info.setdefault("retrieve_notification_emails", [])
            delivery = (recipient, notification_type)
            if delivery not in session_queue:
                session_queue.append(delivery)
