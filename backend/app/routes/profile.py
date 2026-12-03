"""Account profile pictures and campus-user account settings."""

import asyncio
import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import create_access_token, hash_password, require_roles, verify_password
from ..database import get_db
from ..image_storage import IMAGE_TYPES, PROFILE_PICTURE_DIR, image_extension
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
MAX_PROFILE_PICTURE_BYTES = 2 * 1024 * 1024
PROFILE_ROLES = ("CAMPUS_USER", "STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN")


@router.post("/picture", response_model=ProfileRead, summary="Upload your profile picture")
async def upload_profile_picture(
    image: UploadFile = File(description="JPEG, PNG, or WebP profile picture; maximum 2 MB"),
    user: User = Depends(require_roles(*PROFILE_ROLES)),
    db: Session = Depends(get_db),
) -> User:
    """Save one small, validated picture for the signed-in account."""
    contents = await image.read(MAX_PROFILE_PICTURE_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="Choose a profile picture first.")
    if len(contents) > MAX_PROFILE_PICTURE_BYTES:
        raise HTTPException(status_code=413, detail="Profile pictures must be 2 MB or smaller.")
    extension = image_extension(image.content_type, contents)
    if extension is None or image.content_type not in IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Use a JPEG, PNG, or WebP image.")

    PROFILE_PICTURE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    new_path = PROFILE_PICTURE_DIR / filename
    try:
        new_path.write_bytes(contents)
        old_filename = user.profile_picture_filename
        user.profile_picture_filename = filename
        record_activity(
            db,
            actor_user_id=user.id,
            event_type="PROFILE_PICTURE_UPDATED",
            summary="A user updated their profile picture.",
            target_type="user",
            target_id=user.id,
        )
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        new_path.unlink(missing_ok=True)
        raise

    if old_filename:
        old_path = _profile_picture_path(old_filename)
        if old_path:
            try:
                old_path.unlink(missing_ok=True)
            except OSError as error:
                logger.warning("Old profile picture cleanup failed (%s).", type(error).__name__)
    return user


@router.get("/picture", summary="View your profile picture")
def read_profile_picture(user: User = Depends(require_roles(*PROFILE_ROLES))) -> FileResponse:
    """Return only the signed-in user's picture; the endpoint is never public."""
    image_path = _profile_picture_path(user.profile_picture_filename)
    if image_path is None:
        raise HTTPException(status_code=404, detail="No profile picture has been uploaded.")
    media_type = next((mime for mime, (extension, _) in IMAGE_TYPES.items() if extension == image_path.suffix.lower()), None)
    if media_type is None:
        raise HTTPException(status_code=404, detail="The profile picture is unavailable.")
    return FileResponse(
        image_path,
        media_type=media_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/picture", response_model=ProfileRead, summary="Remove your profile picture")
def delete_profile_picture(
    user: User = Depends(require_roles(*PROFILE_ROLES)),
    db: Session = Depends(get_db),
) -> User:
    """Remove the signed-in user's picture and restore the initials avatar."""
    old_filename = user.profile_picture_filename
    if old_filename is None:
        return user
    user.profile_picture_filename = None
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="PROFILE_PICTURE_REMOVED",
        summary="A user removed their profile picture.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)
    old_path = _profile_picture_path(old_filename)
    if old_path:
        try:
            old_path.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("Removed profile picture cleanup failed (%s).", type(error).__name__)
    return user


def _profile_picture_path(filename: str | None) -> Path | None:
    """Resolve only a stored basename inside the profile picture directory."""
    if not filename or Path(filename).name != filename:
        return None
    path = (PROFILE_PICTURE_DIR / filename).resolve()
    if path.parent != PROFILE_PICTURE_DIR.resolve() or not path.is_file():
        return None
    return path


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
