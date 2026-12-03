"""Registration, login, password recovery, and current-user API routes."""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import create_access_token, get_current_user, get_jwt_secret, hash_password, verify_password
from ..database import get_db
from ..models import EmailVerificationCode, PasswordResetCode, User, current_time
from ..models import PlatformSetting
from ..schemas import (
    ForgotPasswordRequest,
    EmailVerificationRequest,
    LoginRequest,
    PasswordResetMessage,
    ResetPasswordRequest,
    TokenRead,
    UserRead,
    UserRegistration,
    RegistrationResult,
)
from ..services.audit import record_activity
from ..rate_limit import limit_request
from ..services.email import (
    EmailNotConfigured,
    get_smtp_settings,
    send_email_verification_email,
    send_password_reset_email,
    send_password_changed_email,
    send_welcome_email,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])
RESERVED_ADMIN_EMAILS = {"yashonmars@gmail.com", "omyadav120910@gmail.com"}
RESET_CODE_TTL = timedelta(minutes=10)
RESET_CODE_RESEND_WAIT = timedelta(seconds=60)
RESET_CODE_MAX_ATTEMPTS = 5
GENERIC_RESET_MESSAGE = "If this email belongs to an active Retrieve account, check its inbox for a password reset code."
GENERIC_VERIFICATION_MESSAGE = "If this email belongs to an unverified Retrieve account, a code will be sent. If it does not arrive, you can request another after 60 seconds."
VERIFICATION_CODE_TTL = timedelta(minutes=10)
VERIFICATION_CODE_RESEND_WAIT = timedelta(seconds=60)
VERIFICATION_CODE_MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)


def _password_reset_digest(user_id: int, otp: str) -> str:
    """Hash a short OTP with the server secret so the stored code is not reusable."""
    message = f"findly-password-reset:{user_id}:{otp}".encode("utf-8")
    return hmac.new(get_jwt_secret().encode("utf-8"), message, hashlib.sha256).hexdigest()


def _email_verification_digest(user_id: int, otp: str) -> str:
    """Hash the verification OTP with a purpose-specific server-secret digest."""
    message = f"findly-email-verification:{user_id}:{otp}".encode("utf-8")
    return hmac.new(get_jwt_secret().encode("utf-8"), message, hashlib.sha256).hexdigest()


def _utc(value: datetime) -> datetime:
    """SQLite may return a naive datetime even when UTC was originally saved."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def signup_otp_skipped() -> bool:
    """Allow an explicit local preview bypass, never on a production host."""
    return (
        os.getenv("APP_ENV", "development").strip().casefold() != "production"
        and os.getenv("SKIP_SIGNUP_OTP", "false").strip().casefold() == "true"
    )


@router.post("/register", response_model=RegistrationResult, status_code=status.HTTP_202_ACCEPTED)
async def register(payload: UserRegistration, request: Request, db: Session = Depends(get_db)) -> RegistrationResult:
    """Create a campus account only. Staff and Admin accounts are provisioned separately."""
    registration_setting = db.get(PlatformSetting, "campus_registration_enabled")
    if registration_setting and registration_setting.value.lower() != "true":
        raise HTTPException(status_code=403, detail="Campus account registration is currently closed.")

    email = str(payload.email).strip().lower()
    limit_request(request, "register", email, limit=10, window_seconds=3600)
    if email in RESERVED_ADMIN_EMAILS:
        raise HTTPException(status_code=409, detail="This email address cannot be registered through the public sign-up form.")
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user:
        raise HTTPException(status_code=409, detail="An account with that email already exists.")

    skip_otp = signup_otp_skipped()
    if not skip_otp:
        try:
            mail_settings = get_smtp_settings()
        except EmailNotConfigured as error:
            raise HTTPException(
                status_code=503,
                detail="Email verification is not configured. Contact the Retrieve administrator.",
            ) from error

    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        campus_affiliation=(payload.campus_affiliation or "OTHER") if payload.role == "CAMPUS_USER" else None,
        # The temporary bypass creates an active account, not a permanently
        # unverified account that would become unusable when the flag is reset.
        email_verified=skip_otp,
    )
    db.add(user)
    try:
        db.flush()
        record_activity(
            db,
            actor_user_id=user.id,
            event_type="ACCOUNT_CREATED",
            summary="A Retrieve account was created.",
            target_type="user",
            target_id=user.id,
        )
        if skip_otp:
            db.commit()
            return RegistrationResult(message="Account created. You can sign in.", verification_required=False)
        now = current_time()
        otp = f"{secrets.randbelow(1_000_000):06d}"
        verification_code = EmailVerificationCode(
            user_id=user.id,
            code_digest=_email_verification_digest(user.id, otp),
            created_at=now,
            expires_at=now + VERIFICATION_CODE_TTL,
            failed_attempts=0,
        )
        db.add(verification_code)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with that email already exists.") from error
    delivery_failed = False
    try:
        await asyncio.to_thread(send_email_verification_email, mail_settings, email, otp)
    except Exception as error:
        # Keep the account unverified; the verification page can request another code.
        db.delete(verification_code)
        db.commit()
        logger.error("Verification email delivery failed (%s).", type(error).__name__)
        delivery_failed = True
    return RegistrationResult(
        verification_required=True,
        verification_delivery_failed=delivery_failed,
        message=(
            "Account created, but the email could not be delivered. Use the resend option on the verification page."
            if delivery_failed
            else "Account created. Check your email for a six-digit verification code."
        ),
    )


@router.post("/login", response_model=TokenRead)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenRead:
    """Check an email/password pair and return a signed bearer token."""
    email = str(payload.email).strip().lower()
    limit_request(request, "login", email, limit=12, window_seconds=300)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    requested_portal = payload.account_type or "CAMPUS_USER"
    account_matches = (
        user.role in ("MAIN_ADMIN", "SECONDARY_ADMIN") if payload.account_type == "ADMIN"
        else user.role == requested_portal
    )
    if not account_matches:
        raise HTTPException(status_code=403, detail="Use the sign-in page for your Retrieve account type.")
    if not user.email_verified and not (user.role == "CAMPUS_USER" and signup_otp_skipped()):
        raise HTTPException(status_code=403, detail="Verify your email address before signing in.")
    user.last_login_at = current_time()
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="ACCOUNT_SIGNED_IN",
        summary="A Retrieve account signed in.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)
    return TokenRead(access_token=create_access_token(user), user=UserRead.model_validate(user))


@router.post(
    "/verify-email",
    response_model=PasswordResetMessage,
    summary="Verify a new campus account email address",
)
async def verify_email(payload: EmailVerificationRequest, request: Request, db: Session = Depends(get_db)) -> PasswordResetMessage:
    """Activate a campus account after checking its single-use email code."""
    invalid_code = HTTPException(status_code=400, detail="The code is invalid or expired.")
    limit_request(request, "verify-email", payload.email, limit=8, window_seconds=600)
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or user.email_verified or not user.is_active:
        raise invalid_code

    code = db.get(EmailVerificationCode, user.id)
    now = current_time()
    if code is None:
        raise invalid_code
    if _utc(code.expires_at) <= now or code.failed_attempts >= VERIFICATION_CODE_MAX_ATTEMPTS:
        db.delete(code)
        db.commit()
        raise invalid_code

    submitted_digest = _email_verification_digest(user.id, payload.otp)
    if not hmac.compare_digest(code.code_digest, submitted_digest):
        code.failed_attempts += 1
        if code.failed_attempts >= VERIFICATION_CODE_MAX_ATTEMPTS:
            db.delete(code)
        db.commit()
        raise invalid_code

    user.email_verified = True
    db.delete(code)
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="ACCOUNT_EMAIL_VERIFIED",
        summary="A Retrieve account verified its email address.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    try:
        await asyncio.to_thread(send_welcome_email, get_smtp_settings(), user.email, user.name)
    except Exception as error:
        # Verification remains successful even if the optional welcome email fails.
        logger.info("Welcome email delivery failed (%s).", type(error).__name__)
    return PasswordResetMessage(message="Email verified. You can now sign in.")


@router.post(
    "/resend-verification",
    response_model=PasswordResetMessage,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send another email verification code",
)
async def resend_verification(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetMessage:
    """Resend a verification code without disclosing whether an address is registered."""
    limit_request(request, "resend-verification", payload.email, limit=5, window_seconds=900)
    try:
        mail_settings = get_smtp_settings()
    except EmailNotConfigured as error:
        raise HTTPException(
            status_code=503,
            detail="Email verification is not configured. Contact the Retrieve administrator.",
        ) from error

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or user.email_verified or not user.is_active or user.password_hash is None:
        return PasswordResetMessage(message=GENERIC_VERIFICATION_MESSAGE)

    now = current_time()
    saved_code = db.get(EmailVerificationCode, user.id)
    if saved_code and _utc(saved_code.created_at) + VERIFICATION_CODE_RESEND_WAIT > now:
        return PasswordResetMessage(message=GENERIC_VERIFICATION_MESSAGE)
    if saved_code:
        db.delete(saved_code)
        db.flush()

    otp = f"{secrets.randbelow(1_000_000):06d}"
    verification_code = EmailVerificationCode(
        user_id=user.id,
        code_digest=_email_verification_digest(user.id, otp),
        created_at=now,
        expires_at=now + VERIFICATION_CODE_TTL,
        failed_attempts=0,
    )
    db.add(verification_code)
    db.commit()

    try:
        await asyncio.to_thread(send_email_verification_email, mail_settings, payload.email, otp)
    except Exception as error:
        db.delete(verification_code)
        db.commit()
        logger.error("Verification email delivery failed (%s).", type(error).__name__)
    return PasswordResetMessage(message=GENERIC_VERIFICATION_MESSAGE)


@router.post(
    "/forgot-password",
    response_model=PasswordResetMessage,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Email a password reset code",
)
async def request_password_reset(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetMessage:
    """Send a short-lived one-time code without disclosing account existence."""
    limit_request(request, "forgot-password", payload.email, limit=5, window_seconds=900)
    try:
        mail_settings = get_smtp_settings()
    except EmailNotConfigured as error:
        # Checked before looking up the account so every address gets the same configuration response.
        raise HTTPException(
            status_code=503,
            detail="Password reset email is not configured. Contact the Retrieve administrator.",
        ) from error

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or user.password_hash is None or not user.is_active or not user.email_verified:
        return PasswordResetMessage(message=GENERIC_RESET_MESSAGE)

    now = current_time()
    saved_code = db.get(PasswordResetCode, user.id)
    if saved_code and _utc(saved_code.created_at) + RESET_CODE_RESEND_WAIT > now:
        return PasswordResetMessage(message=GENERIC_RESET_MESSAGE)
    if saved_code:
        db.delete(saved_code)
        db.flush()

    otp = f"{secrets.randbelow(1_000_000):06d}"
    reset_code = PasswordResetCode(
        user_id=user.id,
        code_digest=_password_reset_digest(user.id, otp),
        created_at=now,
        expires_at=now + RESET_CODE_TTL,
        failed_attempts=0,
    )
    db.add(reset_code)
    db.commit()

    try:
        await asyncio.to_thread(send_password_reset_email, mail_settings, payload.email, otp)
    except Exception as error:
        # Keep the public response identical for known and unknown addresses.
        db.delete(reset_code)
        db.commit()
        logger.error("Password reset email delivery failed (%s).", type(error).__name__)

    return PasswordResetMessage(message=GENERIC_RESET_MESSAGE)


@router.post(
    "/reset-password",
    response_model=PasswordResetMessage,
    summary="Verify a password reset code and save a new password",
)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetMessage:
    """Check a single-use code, replace the password hash, and invalidate old JWTs."""
    invalid_code = HTTPException(status_code=400, detail="The code is invalid or expired.")
    limit_request(request, "reset-password", payload.email, limit=8, window_seconds=600)
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or user.password_hash is None or not user.is_active or not user.email_verified:
        raise invalid_code

    reset_code = db.get(PasswordResetCode, user.id)
    now = current_time()
    if reset_code is None:
        raise invalid_code
    if _utc(reset_code.expires_at) <= now or reset_code.failed_attempts >= RESET_CODE_MAX_ATTEMPTS:
        db.delete(reset_code)
        db.commit()
        raise invalid_code

    submitted_digest = _password_reset_digest(user.id, payload.otp)
    if not hmac.compare_digest(reset_code.code_digest, submitted_digest):
        reset_code.failed_attempts += 1
        if reset_code.failed_attempts >= RESET_CODE_MAX_ATTEMPTS:
            db.delete(reset_code)
        db.commit()
        raise invalid_code

    user.password_hash = hash_password(payload.new_password)
    user.auth_version += 1
    db.delete(reset_code)
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="ACCOUNT_PASSWORD_RESET",
        summary="A Retrieve account password was reset using an email code.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    try:
        await asyncio.to_thread(send_password_changed_email, get_smtp_settings(), user.email)
    except Exception as error:
        # The password change has already completed; a security-email failure cannot undo it.
        logger.info("Password-change notice delivery failed (%s).", type(error).__name__)
    return PasswordResetMessage(message="Your password has been reset. You can now sign in with the new password.")


@router.get("/me", response_model=UserRead)
def read_current_user(user: User = Depends(get_current_user)) -> User:
    """Return the signed-in user's public profile, without their password hash."""
    return user
