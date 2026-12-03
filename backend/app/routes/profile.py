"""Campus-user profile and account settings."""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import create_access_token, hash_password, require_roles, verify_password
from ..database import get_db
from ..models import NotificationPreference, User
from ..schemas import (
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
    PasswordChange,
    ProfileRead,
    ProfileUpdate,
    TokenRead,
    UserRead,
)
from ..services.audit import record_activity
from ..services.email import get_smtp_settings, send_password_changed_email

router = APIRouter(prefix="/api/profile", tags=["profile"])
logger = logging.getLogger(__name__)


@router.get("", response_model=ProfileRead)
def read_profile(user: User = Depends(require_roles("CAMPUS_USER"))) -> User:
    """Return the current campus account without authentication secrets."""
    return user


@router.patch("", response_model=ProfileRead)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> User:
    """Change the person's name or campus affiliation, never their role or email."""
    user.name = payload.name
    user.campus_affiliation = payload.campus_affiliation
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="PROFILE_UPDATED",
        summary="A campus user updated profile details.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/password", response_model=TokenRead)
async def change_password(
    payload: PasswordChange,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> TokenRead:
    """Verify the current password, hash its replacement, and invalidate old tokens."""
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=400,
            detail="Choose a password you have not used for this account.",
        )
    user.password_hash = hash_password(payload.new_password)
    user.auth_version += 1
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="PASSWORD_CHANGED",
        summary="A campus user changed their password.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)
    try:
        await asyncio.to_thread(send_password_changed_email, get_smtp_settings(), user.email)
    except Exception as error:
        # Changing the password and revoking old sessions must not depend on SMTP.
        logger.info("Password-change notice delivery failed (%s).", type(error).__name__)
    # Give this browser a fresh token; every previously issued token is invalid now.
    return TokenRead(access_token=create_access_token(user), user=UserRead.model_validate(user))


@router.get("/notifications", response_model=NotificationPreferenceRead)
def read_notification_preferences(
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> NotificationPreferenceRead:
    """Return saved preferences or the documented defaults."""
    preferences = db.get(NotificationPreference, user.id)
    if preferences:
        return NotificationPreferenceRead.model_validate(preferences)
    return NotificationPreferenceRead()


@router.put("/notifications", response_model=NotificationPreferenceRead)
def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> NotificationPreference:
    """Persist in-app and optional email notice choices."""
    preferences = db.get(NotificationPreference, user.id)
    if preferences is None:
        preferences = NotificationPreference(user_id=user.id)
        db.add(preferences)
    for field, value in payload.model_dump().items():
        setattr(preferences, field, value)
    db.commit()
    db.refresh(preferences)
    return preferences
