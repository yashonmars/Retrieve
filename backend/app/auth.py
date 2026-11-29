"""Password, JWT, and role checks used by the API routes."""

from datetime import datetime, timedelta, timezone
import os

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import User


password_hasher = PasswordHash.recommended()
# Checking a dummy hash makes a wrong email take about as long as a wrong password.
DUMMY_PASSWORD_HASH = password_hasher.hash("not-a-real-findly-password")
bearer_scheme = HTTPBearer(auto_error=False)


def get_jwt_secret() -> str:
    """Read the signing secret from the environment, never from source code."""
    secret = os.getenv("JWT_SECRET_KEY", "")
    if len(secret) < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to a random value with at least 32 characters.")
    return secret


def get_jwt_expire_minutes() -> int:
    """Read a bounded token lifetime so a bad environment value fails clearly."""
    try:
        minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    except ValueError as error:
        raise RuntimeError("JWT_EXPIRE_MINUTES must be a positive whole number no greater than 1440.") from error
    if not 1 <= minutes <= 1440:
        raise RuntimeError("JWT_EXPIRE_MINUTES must be between 1 and 1440.")
    return minutes


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, saved_hash: str | None) -> bool:
    return password_hasher.verify(password, saved_hash or DUMMY_PASSWORD_HASH) and saved_hash is not None


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=get_jwt_expire_minutes())
    payload = {"sub": str(user.id), "ver": user.auth_version, "iat": now, "exp": expires_at}
    return jwt.encode(payload, get_jwt_secret(), algorithm="HS256")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sign in to use this endpoint.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized

    try:
        payload = jwt.decode(credentials.credentials, get_jwt_secret(), algorithms=["HS256"])
        user_id = int(payload["sub"])
        token_version = int(payload.get("ver", 0))
    except (InvalidTokenError, KeyError, TypeError, ValueError, RuntimeError) as error:
        raise unauthorized from error

    user = db.scalar(select(User).where(User.id == user_id))
    if (
        user is None
        or user.password_hash is None
        or user.email is None
        or not user.is_active
        or token_version != user.auth_version
    ):
        raise unauthorized
    return user


def require_roles(*allowed_roles: str):
    """Require one of the listed roles; restricted staff/admin APIs use HTTP 403 even without a token."""
    restricted = any(role in {"STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN"} for role in allowed_roles)

    def check_role(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        db: Session = Depends(get_db),
    ) -> User:
        if credentials is None:
            raise HTTPException(status_code=403 if restricted else 401, detail="Sign in with an authorized account.")
        try:
            payload = jwt.decode(credentials.credentials, get_jwt_secret(), algorithms=["HS256"])
            user_id = int(payload["sub"])
            token_version = int(payload.get("ver", 0))
        except (InvalidTokenError, KeyError, TypeError, ValueError, RuntimeError) as error:
            raise HTTPException(status_code=403 if restricted else 401, detail="Sign in with an authorized account.") from error
        user = db.scalar(select(User).where(User.id == user_id))
        if (
            user is None
            or user.password_hash is None
            or user.email is None
            or not user.is_active
            or token_version != user.auth_version
        ):
            raise HTTPException(status_code=403 if restricted else 401, detail="Sign in with an authorized account.")
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Your role cannot use this endpoint.")
        return user

    return check_role

