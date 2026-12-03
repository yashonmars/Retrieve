"""Mocked SMTP settings, templates, transport, and retry tests."""

from email.message import EmailMessage
import pytest

from backend.app.services import email as email_service


def _settings(monkeypatch):
    monkeypatch.setenv("SMTP_ENABLED", "true")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "retrieve.lostfound@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-app-password-not-real")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "retrieve.lostfound@gmail.com")
    monkeypatch.setenv("SMTP_FROM_NAME", "Retrieve")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("SMTP_USE_SSL", "false")
    monkeypatch.setenv("SMTP_TIMEOUT", "15")
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://retrieve.vercel.app")
    return email_service.get_smtp_settings()


def test_smtp_settings_support_gmail_starttls_and_timeout(monkeypatch):
    settings = _settings(monkeypatch)
    assert settings.host == "smtp.gmail.com"
    assert settings.use_tls is True
    assert settings.use_ssl is False
    assert settings.timeout == 15
    assert settings.password == "test-app-password-not-real"


def test_smtp_disabled_and_conflicting_encryption_are_rejected(monkeypatch):
    _settings(monkeypatch)
    monkeypatch.setenv("SMTP_ENABLED", "false")
    with pytest.raises(email_service.EmailNotConfigured):
        email_service.get_smtp_settings()
    monkeypatch.setenv("SMTP_ENABLED", "true")
    monkeypatch.setenv("SMTP_USE_SSL", "true")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    with pytest.raises(email_service.EmailNotConfigured):
        email_service.get_smtp_settings()


def test_verification_email_has_text_html_code_and_safe_branding(monkeypatch):
    settings = _settings(monkeypatch)
    captured: list[EmailMessage] = []

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            pass

        def starttls(self, **_kwargs):
            pass

        def login(self, username, password):
            assert username == settings.username
            assert password == settings.password

        def send_message(self, message):
            captured.append(message)

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    email_service.send_email_verification_email(settings, "student@example.com", "004219")

    assert len(captured) == 1
    message = captured[0]
    assert message["From"] == "Retrieve <retrieve.lostfound@gmail.com>"
    assert "004219" in message.get_body(preferencelist=("plain",)).get_content()
    html_body = message.get_body(preferencelist=("html",)).get_content()
    assert "004219" in html_body
    assert "Retrieve" in html_body
    assert "not an official university service" in message.get_body(preferencelist=("plain",)).get_content()
    delivery_log = email_service.list_smtp_delivery_logs(1)[0]
    assert delivery_log["email_type"] == "verification"
    assert delivery_log["recipient_hint"] == "s***@example.com"
    assert "004219" not in str(delivery_log)


def test_html_templates_escape_user_content(monkeypatch):
    settings = _settings(monkeypatch)
    captured = []

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            pass

        def starttls(self, **_kwargs):
            pass

        def login(self, *_args):
            pass

        def send_message(self, message):
            captured.append(message)

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    email_service.send_welcome_email(settings, "student@example.com", "<img src=x>")
    html_body = captured[0].get_body(preferencelist=("html",)).get_content()
    assert "&lt;img src=x&gt;" in html_body
    assert "<img src=x>" not in html_body


def test_transient_smtp_failure_retries_then_succeeds(monkeypatch):
    settings = _settings(monkeypatch)
    attempts = []
    monkeypatch.setattr(email_service.time, "sleep", lambda _seconds: None)

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            pass

        def starttls(self, **_kwargs):
            pass

        def login(self, *_args):
            pass

        def send_message(self, _message):
            attempts.append(True)
            if len(attempts) == 1:
                raise OSError("private provider response")

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    email_service.send_notification_email(settings, "student@example.com", "POSSIBLE_MATCH")
    assert len(attempts) == 2


def test_header_injection_is_rejected_before_smtp(monkeypatch):
    settings = _settings(monkeypatch)
    with pytest.raises(ValueError):
        email_service.send_test_email(settings, "student@example.com\r\nBcc: victim@example.com")


def test_smtp_errors_map_to_safe_codes():
    from smtplib import SMTPAuthenticationError, SMTPRecipientsRefused

    assert email_service.smtp_error_code(SMTPAuthenticationError(535, b"private app password rejected")) == "authentication_failed"
    assert email_service.smtp_error_code(SMTPRecipientsRefused({})) == "recipient_rejected"
    assert email_service.smtp_error_code(RuntimeError("secret provider stack trace")) == "email_service_error"
