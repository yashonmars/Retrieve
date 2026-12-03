"""Email OTP expiry, retry, lockout, and reset tests using the captured test mailbox."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import main
from backend.app.models import EmailVerificationCode, PasswordResetCode, User
from backend.app.routes import auth as auth_routes
from backend.tests.test_auth import client, login, register


def _register_unverified(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/auth/register",
        json={"name": "Email Test", "email": email, "password": "findly-password-123"},
    )
    assert response.status_code == 202
    return response.json()["message"]


def test_verification_code_expires(client: TestClient, verification_mailbox):
    email = "expiry@example.test"
    _register_unverified(client, email)
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        code = db.get(EmailVerificationCode, user.id)
        assert code is not None
        code.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    rejected = client.post("/api/auth/verify-email", json={"email": email, "otp": verification_mailbox[email]})
    assert rejected.status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": "findly-password-123"}).status_code == 403


def test_failed_signup_email_keeps_account_unverified_and_allows_retry(client: TestClient, monkeypatch, verification_mailbox):
    email = "retry-mail@example.test"
    attempts = 0
    welcomes = []

    def fail_once(_settings, _recipient, _code):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("private SMTP connection detail")
        verification_mailbox[email] = _code

    monkeypatch.setattr(auth_routes, "send_email_verification_email", fail_once)
    monkeypatch.setattr(auth_routes, "send_welcome_email", lambda _settings, recipient, name: welcomes.append((recipient, name)))
    registration = client.post(
        "/api/auth/register",
        json={"name": "Retry Mail", "email": email, "password": "findly-password-123"},
    )
    assert registration.status_code == 202
    assert registration.json()["verification_required"] is True
    assert registration.json()["verification_delivery_failed"] is True
    assert "private SMTP connection detail" not in registration.text
    assert client.post("/api/auth/login", json={"email": email, "password": "findly-password-123"}).status_code == 403

    resent = client.post("/api/auth/resend-verification", json={"email": email})
    assert resent.status_code == 202
    assert email in verification_mailbox
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": verification_mailbox[email]}).status_code == 200
    assert welcomes == [(email, "Retry Mail")]


def test_verification_code_is_single_use_and_locks_after_five_wrong_attempts(client: TestClient, verification_mailbox):
    email = "attempt-limit@example.test"
    _register_unverified(client, email)
    correct_code = verification_mailbox[email]
    wrong_code = "000000" if correct_code != "000000" else "000001"
    for _ in range(5):
        assert client.post("/api/auth/verify-email", json={"email": email, "otp": wrong_code}).status_code == 400

    assert client.post("/api/auth/verify-email", json={"email": email, "otp": correct_code}).status_code == 400
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None and not user.email_verified
        assert db.get(EmailVerificationCode, user.id) is None


def test_verification_resend_waits_sixty_seconds_then_replaces_code(client: TestClient, verification_mailbox):
    email = "resend@example.test"
    _register_unverified(client, email)
    old_code = verification_mailbox[email]
    old_digest = None
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        saved = db.get(EmailVerificationCode, user.id)
        assert saved is not None
        old_digest = saved.code_digest

    early = client.post("/api/auth/resend-verification", json={"email": email})
    assert early.status_code == 202
    assert verification_mailbox[email] == old_code

    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        saved = db.get(EmailVerificationCode, user.id)
        assert saved is not None
        saved.created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
        db.commit()

    resent = client.post("/api/auth/resend-verification", json={"email": email})
    assert resent.status_code == 202
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        saved = db.get(EmailVerificationCode, user.id)
        assert saved is not None and saved.code_digest != old_digest


def test_password_reset_resend_reset_and_session_invalidation(client: TestClient, monkeypatch):
    email = "reset-flow@example.test"
    register(client, "CAMPUS_USER", email)
    existing_token = login(client, email)
    captured_codes: list[str] = []
    changed_notice = []
    monkeypatch.setattr(auth_routes, "send_password_reset_email", lambda _settings, _recipient, code: captured_codes.append(code))
    monkeypatch.setattr(auth_routes, "send_password_changed_email", lambda _settings, recipient: changed_notice.append(recipient))

    requested = client.post("/api/auth/forgot-password", json={"email": email})
    assert requested.status_code == 202
    assert "reset code" in requested.json()["message"]
    assert len(captured_codes) == 1

    # The first code remains active during the resend cooldown.
    client.post("/api/auth/forgot-password", json={"email": email})
    assert len(captured_codes) == 1
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        saved = db.get(PasswordResetCode, user.id)
        assert saved is not None
        saved.created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
        db.commit()
    client.post("/api/auth/forgot-password", json={"email": email})
    assert len(captured_codes) == 2

    new_password = "new-secure-password-456"
    reset = client.post("/api/auth/reset-password", json={"email": email, "otp": captured_codes[-1], "new_password": new_password})
    assert reset.status_code == 200
    assert changed_notice == [email]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {existing_token}"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": new_password}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"email": email, "otp": captured_codes[-1], "new_password": "another-password-789"}).status_code == 400


def test_password_reset_rejects_expired_code_and_locks_after_five_bad_attempts(client: TestClient, monkeypatch):
    email = "reset-expired@example.test"
    register(client, "CAMPUS_USER", email)
    captured_codes = []
    monkeypatch.setattr(auth_routes, "send_password_reset_email", lambda _settings, _recipient, code: captured_codes.append(code))

    assert client.post("/api/auth/forgot-password", json={"email": email}).status_code == 202
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        reset_code = db.get(PasswordResetCode, user.id)
        assert reset_code is not None
        reset_code.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    expired = client.post("/api/auth/reset-password", json={"email": email, "otp": captured_codes[0], "new_password": "secure-password-888"})
    assert expired.status_code == 400
    assert client.post("/api/auth/forgot-password", json={"email": email}).status_code == 202
    current_code = captured_codes[-1]
    wrong_code = "000000" if current_code != "000000" else "000001"
    for _ in range(5):
        assert client.post("/api/auth/reset-password", json={"email": email, "otp": wrong_code, "new_password": "secure-password-888"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"email": email, "otp": current_code, "new_password": "secure-password-888"}).status_code == 400
