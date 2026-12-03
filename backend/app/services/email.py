"""Secure SMTP delivery and reusable, privacy-conscious Retrieve email templates."""

from dataclasses import dataclass, replace
from collections import deque
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
import html
import os
import smtplib
import ssl
from threading import Lock
import time
from typing import Callable
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email


@dataclass(frozen=True)
class SMTPSettings:
    """SMTP connection values. Credentials stay in this server-only object."""

    host: str
    port: int
    sender: str
    sender_name: str
    username: str | None
    password: str | None
    use_tls: bool
    use_ssl: bool
    timeout: float
    outlook: bool = False


class EmailNotConfigured(Exception):
    """Required SMTP settings are missing, disabled, or invalid."""


class EmailDeliveryError(Exception):
    """An SMTP failure represented by a safe, non-sensitive error code."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


_delivery_log_lock = Lock()
_delivery_logs: deque[dict[str, object]] = deque(maxlen=200)
_delivery_log_id = 0


_NOTIFICATION_COPY = {
    "POSSIBLE_MATCH": ("Potential item match", "A possible match was found for one of your reports."),
    "CLAIM_SUBMITTED": ("Ownership claim update", "There is an update about an ownership claim."),
    "CLAIM_APPROVED": ("Ownership claim approved", "A claim review was completed. Sign in to see the next steps."),
    "CLAIM_REJECTED": ("Ownership claim update", "A claim review was completed. Sign in to review the decision."),
    "CLAIM_EVIDENCE_REQUESTED": ("More information requested", "The Lost & Found Office needs more information. Sign in to respond."),
    "REPORT_STATUS_UPDATED": ("Report status updated", "The status of one of your reports has changed."),
    "HANDOVER_SCHEDULED": ("Collection appointment scheduled", "A collection appointment was scheduled for your account."),
    "HANDOVER_RESCHEDULED": ("Collection appointment updated", "A collection appointment was changed. Sign in to review it."),
    "HANDOVER_CANCELLED": ("Collection appointment cancelled", "A collection appointment was cancelled. Sign in to review it."),
    "HANDOVER_MISSED": ("Collection appointment update", "There is an update about your collection appointment."),
    "ITEM_RETURNED": ("Item recovery confirmed", "A staff member recorded a successful item handover."),
    "RECOGNITION_AWARDED": ("Retrieve recognition earned", "A staff member recorded recognition for a successful item recovery."),
    "SECURITY_ALERT": ("Retrieve security notice", "A security-related change was made to your account."),
}


def get_smtp_settings() -> SMTPSettings:
    """Load and validate SMTP settings without exposing credentials to callers."""
    enabled = _read_bool("SMTP_ENABLED", "true")
    if not enabled:
        raise EmailNotConfigured

    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    raw_sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    if not host or not raw_sender or "\r" in host or "\n" in host:
        raise EmailNotConfigured
    try:
        sender = _validated_address(raw_sender)
    except ValueError as error:
        raise EmailNotConfigured from error
    username = os.getenv("SMTP_USERNAME", "").strip() or None
    password = os.getenv("SMTP_PASSWORD", "") or None
    outlook = os.getenv("SMTP_AUTH_MODE", "password").strip().lower() == "outlook"
    if outlook and (host.lower() != "smtp-mail.outlook.com" or not os.getenv("OUTLOOK_CLIENT_ID", "").strip()):
        raise EmailNotConfigured
    if not outlook and bool(username) != bool(password):
        raise EmailNotConfigured
    if host.lower() == "smtp.gmail.com" and (not username or not password):
        raise EmailNotConfigured
    if outlook and password:
        raise EmailNotConfigured

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        timeout = float(os.getenv("SMTP_TIMEOUT", "15"))
        if not 1 <= port <= 65535 or not 1 <= timeout <= 120:
            raise ValueError
    except ValueError as error:
        raise EmailNotConfigured from error

    use_ssl = _read_bool("SMTP_USE_SSL", "false")
    tls_default = "false" if use_ssl else "true"
    use_tls = _read_bool("SMTP_USE_TLS", tls_default)
    if use_ssl and use_tls:
        raise EmailNotConfigured

    sender_name = os.getenv("SMTP_FROM_NAME", "Retrieve").strip() or "Retrieve"
    try:
        _validate_header(sender_name)
    except ValueError as error:
        raise EmailNotConfigured from error
    return SMTPSettings(
        host=host,
        port=port,
        sender=sender,
        sender_name=sender_name,
        username=username,
        password=password,
        use_tls=use_tls,
        use_ssl=use_ssl,
        timeout=timeout,
        outlook=outlook,
    )


def send_email_verification_email(settings: SMTPSettings, recipient: str, code: str) -> None:
    """Send the six-digit code that activates a new campus account."""
    _send_code_email(
        settings,
        recipient,
        subject="Verify your Retrieve email address",
        headline="Verify your email",
        intro="Use this one-time code to finish creating your Retrieve account.",
        code=code,
        action_path="/verify-email",
        action_label="Verify email",
        email_type="verification",
    )


def send_password_reset_email(settings: SMTPSettings, recipient: str, code: str) -> None:
    """Send a short-lived, single-use password reset code."""
    _send_code_email(
        settings,
        recipient,
        subject="Your Retrieve password reset code",
        headline="Reset your password",
        intro="We received a request to reset the password for this Retrieve account.",
        code=code,
        action_path="/forgot-password",
        action_label="Reset password",
        email_type="password_reset",
    )


def send_welcome_email(settings: SMTPSettings, recipient: str, name: str) -> None:
    """Welcome an account after its email address has been verified."""
    safe_name = _validate_text(name, max_length=120)
    _send_template(
        settings,
        recipient,
        subject="Welcome to Retrieve",
        headline=f"Welcome, {safe_name}",
        body="Your email is verified and your campus account is ready. Sign in to report or find campus items.",
        action_path="/login",
        action_label="Sign in to Retrieve",
        email_type="welcome",
    )


def send_password_changed_email(settings: SMTPSettings, recipient: str) -> None:
    """Notify a verified account after its password has been changed."""
    _send_template(
        settings,
        recipient,
        subject="Your Retrieve password was changed",
        headline="Password changed",
        body="The password for your Retrieve account was changed. If you did not make this change, reset your password and contact the Lost & Found Office.",
        action_path="/forgot-password",
        action_label="Secure my account",
        security_note="This is an essential account-security email and cannot be disabled in notification preferences.",
        email_type="password_changed",
    )


def send_notification_email(settings: SMTPSettings, recipient: str, notification_type: str = "ACCOUNT_UPDATE") -> None:
    """Send an optional brief event notice without item details or claim evidence."""
    headline, body = _NOTIFICATION_COPY.get(
        notification_type,
        ("You have a Retrieve update", "There is a new account update. Sign in to Retrieve to review it."),
    )
    _send_template(
        settings,
        recipient,
        subject=f"Retrieve: {headline}",
        headline=headline,
        body=body,
        action_path="/login",
        action_label="Review update",
        security_note="Sensitive item ownership details are not included in this email.",
        email_type=notification_type if notification_type in _NOTIFICATION_COPY else "account_update",
    )


def send_test_email(settings: SMTPSettings, recipient: str) -> None:
    """Send a controlled delivery check to the authorized admin's own mailbox."""
    _send_template(
        settings,
        recipient,
        subject="Retrieve SMTP test message",
        headline="Email delivery is working",
        body="This test message confirms that the Retrieve backend can send email through its configured SMTP service.",
        action_path="/admin/settings",
        action_label="Open Retrieve settings",
        security_note="If you did not request this test, ignore this message.",
        email_type="smtp_test",
    )


def check_smtp_connection(settings: SMTPSettings) -> None:
    """Connect, negotiate encrypted transport, and authenticate without sending mail."""
    # Admin settings is loaded during page rendering, so cap its read-only check
    # to one short connection attempt; real sends have bounded retries separately.
    _connect_and_authenticate(replace(settings, timeout=min(settings.timeout, 5)))


def smtp_error_code(error: BaseException) -> str:
    """Map provider errors to safe labels; never return raw server text or credentials."""
    if isinstance(error, EmailNotConfigured):
        return "not_configured"
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return "authentication_failed"
    if isinstance(error, ssl.SSLError):
        return "tls_connection_failed"
    if isinstance(error, smtplib.SMTPNotSupportedError):
        return "tls_not_supported"
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return "recipient_rejected"
    if isinstance(error, (TimeoutError, OSError, smtplib.SMTPServerDisconnected)):
        return "connection_failed"
    if isinstance(error, smtplib.SMTPResponseException):
        if error.smtp_code in {421, 450, 451, 452}:
            return "provider_temporarily_unavailable"
        return "provider_rejected_request"
    if isinstance(error, EmailDeliveryError):
        return error.code
    if isinstance(error, ValueError):
        return "invalid_email_configuration"
    return "email_service_error"


def mask_email_address(address: str) -> str:
    """Return a log-safe address hint without the full local part."""
    local, separator, domain = address.partition("@")
    if not separator:
        return "hidden"
    return f"{local[:1]}***@{domain}"


def list_smtp_delivery_logs(limit: int = 20) -> list[dict[str, object]]:
    """Return recent in-process delivery events containing no codes or full addresses."""
    with _delivery_log_lock:
        return list(_delivery_logs)[:max(1, min(limit, 100))]


def _send_code_email(
    settings: SMTPSettings,
    recipient: str,
    *,
    subject: str,
    headline: str,
    intro: str,
    code: str,
    action_path: str,
    action_label: str,
    email_type: str,
) -> None:
    if len(code) != 6 or not code.isdigit():
        raise ValueError("A six-digit code is required.")
    safe_code = html.escape(code)
    message = _base_message(settings, recipient, subject)
    message.set_content(
        f"{intro}\n\nYour one-time code is: {code}\n\n"
        "This code expires in 10 minutes and can only be used once. If you did not request it, ignore this email.\n\n"
        "Retrieve — Campus Lost & Found Portal. Bennett University student project; not an official university service."
    )
    action_url = _action_url(action_path)
    action_html = _button_html(action_url, action_label) if action_url else ""
    message.add_alternative(
        _render_html(
            headline=headline,
            body=intro,
            code=safe_code,
            action_html=action_html,
            security_note="The code expires in 10 minutes and can only be used once.",
        ),
        subtype="html",
    )
    _send_message(settings, message, email_type=email_type)


def _send_template(
    settings: SMTPSettings,
    recipient: str,
    *,
    subject: str,
    headline: str,
    body: str,
    action_path: str,
    action_label: str,
    email_type: str,
    security_note: str = "Retrieve will never ask you to reply with your password or one-time code.",
) -> None:
    safe_headline = _validate_text(headline, max_length=160)
    safe_body = _validate_text(body, max_length=1000)
    safe_note = _validate_text(security_note, max_length=300)
    message = _base_message(settings, recipient, subject)
    message.set_content(
        f"{safe_headline}\n\n{safe_body}\n\n{safe_note}\n\n"
        "Retrieve — Campus Lost & Found Portal. Bennett University student project; not an official university service."
    )
    action_url = _action_url(action_path)
    action_html = _button_html(action_url, action_label) if action_url else ""
    message.add_alternative(
        _render_html(
            headline=html.escape(safe_headline),
            body=html.escape(safe_body),
            action_html=action_html,
            security_note=html.escape(safe_note),
        ),
        subtype="html",
    )
    _send_message(settings, message, email_type=email_type)


def _base_message(settings: SMTPSettings, recipient: str, subject: str) -> EmailMessage:
    email = _validated_address(recipient)
    _validate_header(subject)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((settings.sender_name, settings.sender))
    message["To"] = email
    return message


def _render_html(
    *,
    headline: str,
    body: str,
    action_html: str,
    security_note: str,
    code: str | None = None,
) -> str:
    code_block = (
        f'<div style="margin:24px 0;padding:18px;background:#edf8f7;border:1px solid #b8deda;'
        f'border-radius:8px;text-align:center;font:700 30px/1.2 Arial,sans-serif;letter-spacing:8px;color:#102f40">{code}</div>'
        if code is not None else ""
    )
    return (
        '<!doctype html><html><body style="margin:0;background:#f4f7f6;font-family:Arial,sans-serif;color:#173244">'
        '<div style="max-width:600px;margin:24px auto;padding:0 14px">'
        '<div style="background:#102f40;color:#fff;padding:20px 24px;border-radius:10px 10px 0 0">'
        '<div style="font-size:25px;font-weight:700;letter-spacing:.4px">Retrieve</div>'
        '<div style="font-size:11px;letter-spacing:2px;color:#63c9bd;margin-top:4px">LOST &amp; FOUND</div></div>'
        '<main style="background:#fff;padding:30px 24px;border:1px solid #dce5e3">'
        f'<h1 style="font-size:23px;margin:0 0 16px;color:#102f40">{headline}</h1>'
        f'<p style="font-size:15px;line-height:1.65">{body}</p>{code_block}{action_html}'
        f'<p style="margin-top:24px;color:#536b77;font-size:12px;line-height:1.6">{security_note}</p></main>'
        '<footer style="background:#edf2f1;padding:18px 24px;border-radius:0 0 10px 10px;color:#536b77;font-size:11px;line-height:1.6">'
        'Retrieve — Campus Lost &amp; Found Portal<br>Bennett University student project; not an official university service.'
        '</footer></div></body></html>'
    )


def _button_html(url: str, label: str) -> str:
    return (
        f'<p style="margin:24px 0"><a href="{html.escape(url, quote=True)}" '
        'style="display:inline-block;background:#0a9e9b;color:#fff;padding:12px 19px;border-radius:7px;'
        f'text-decoration:none;font-weight:700">{html.escape(_validate_text(label, max_length=50))}</a></p>'
    )


def _action_url(path: str) -> str | None:
    origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc or parsed.username or parsed.password:
        return None
    if not path.startswith("/") or path.startswith("//"):
        return None
    return f"{origin}{path}"


def _validated_address(value: str) -> str:
    """Normalize a single address and reject header injection or display-name input."""
    _validate_header(value)
    _, parsed_address = parseaddr(value)
    if not parsed_address or parsed_address != value:
        raise ValueError("A single email address is required.")
    try:
        return validate_email(value, check_deliverability=False).normalized
    except EmailNotValidError as error:
        raise ValueError("A valid email address is required.") from error


def _validate_header(value: str) -> None:
    if "\r" in value or "\n" in value:
        raise ValueError("Email headers cannot contain newlines.")


def _read_bool(name: str, default: str) -> bool:
    value = os.getenv(name, default).strip().casefold()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise EmailNotConfigured


def _validate_text(value: str, *, max_length: int) -> str:
    value = str(value).strip()
    if len(value) > max_length:
        raise ValueError("Email template text is too long.")
    return value


def _connect_and_authenticate(settings: SMTPSettings) -> None:
    context = ssl.create_default_context()
    if settings.use_ssl:
        smtp = smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=settings.timeout,
            context=context,
        )
    else:
        smtp = smtplib.SMTP(
            settings.host,
            settings.port,
            timeout=settings.timeout,
        )
    with smtp:
        smtp.ehlo()
        if settings.use_tls:
            smtp.starttls(context=context)
            smtp.ehlo()
        _authenticate(smtp, settings)


def _send_message(settings: SMTPSettings, message: EmailMessage, *, email_type: str) -> None:
    """Send with bounded retries for transient connection/provider failures."""
    try:
        _retry_transient(lambda: _send_once(settings, message))
    except Exception as error:
        if email_type != "smtp_test":
            _record_delivery(email_type, str(message["To"] or ""), "FAILED", smtp_error_code(error))
        raise
    if email_type != "smtp_test":
        _record_delivery(email_type, str(message["To"] or ""), "SENT", None)


def _record_delivery(email_type: str, recipient: str, status: str, error_code: str | None) -> None:
    global _delivery_log_id
    _, parsed_recipient = parseaddr(recipient)
    with _delivery_log_lock:
        _delivery_log_id += 1
        _delivery_logs.appendleft({
            "id": -_delivery_log_id,
            "email_type": email_type,
            "recipient_hint": mask_email_address(parsed_recipient),
            "status": status,
            "error_code": error_code,
            "summary": f"{email_type.replace('_', ' ').title()} email {status.lower()} for {mask_email_address(parsed_recipient)}.",
            "created_at": datetime.now(timezone.utc),
        })


def _send_once(settings: SMTPSettings, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.use_ssl:
        smtp = smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=settings.timeout,
            context=context,
        )
    else:
        smtp = smtplib.SMTP(
            settings.host,
            settings.port,
            timeout=settings.timeout,
        )
    with smtp:
        smtp.ehlo()
        if settings.use_tls:
            smtp.starttls(context=context)
            smtp.ehlo()
        _authenticate(smtp, settings)
        smtp.send_message(message)


def _authenticate(smtp: smtplib.SMTP, settings: SMTPSettings) -> None:
    if settings.outlook:
        from .outlook import access_token

        token = access_token(settings.sender)
        auth = f"user={settings.sender}\x01auth=Bearer {token}\x01\x01"
        smtp.auth("XOAUTH2", lambda challenge=None: auth if challenge is None else "")
    elif settings.username and settings.password:
        smtp.login(settings.username, settings.password)


def _retry_transient(action: Callable[[], None]) -> None:
    for attempt in range(3):
        try:
            action()
            return
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, ValueError):
            raise
        except smtplib.SMTPResponseException as error:
            if not 400 <= error.smtp_code < 500 or attempt == 2:
                raise
        except (OSError, smtplib.SMTPServerDisconnected) as error:
            if attempt == 2:
                raise EmailDeliveryError(smtp_error_code(error)) from error
        time.sleep(0.2 * (attempt + 1))
