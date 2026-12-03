"""Shared mail capture helpers for tests that use signup email codes."""

import importlib
import sys
from pathlib import Path

import pytest

# Ensure the repository root is importable when pytest is started from another
# directory (for example, directly with a test file path).
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

auth_routes = importlib.import_module("backend.app.routes.auth")
limiter = importlib.import_module("backend.app.rate_limit").limiter


@pytest.fixture(autouse=True)
def clear_test_rate_limit_state(monkeypatch):
    """Keep requests isolated and prohibit real outbound mail in automated tests."""
    limiter.clear()
    monkeypatch.setenv("SMTP_ENABLED", "false")
    yield
    limiter.clear()


@pytest.fixture
def verification_mailbox(monkeypatch):
    """Replace SMTP with a test mailbox that captures, but never sends, OTPs."""
    messages: dict[str, str] = {}
    monkeypatch.setattr(auth_routes, "get_smtp_settings", object)
    monkeypatch.setattr(
        auth_routes,
        "send_email_verification_email",
        lambda _settings, recipient, code: messages.__setitem__(recipient.lower(), code),
    )
    return messages
