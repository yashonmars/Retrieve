"""Shared mail capture helpers for tests that use signup email codes."""

import pytest

from backend.app.routes import auth as auth_routes


@pytest.fixture
def verification_mailbox(monkeypatch):
    """Replace SMTP with a test mailbox that captures, but never sends, OTPs."""
    messages: dict[str, str] = {}
    monkeypatch.setattr(auth_routes, "get_smtp_settings", lambda: object())
    monkeypatch.setattr(
        auth_routes,
        "send_email_verification_email",
        lambda _settings, recipient, code: messages.__setitem__(recipient.lower(), code),
    )
    return messages
