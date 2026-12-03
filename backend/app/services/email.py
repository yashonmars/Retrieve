"""Small SMTP mail sender used by account recovery."""

from dataclasses import dataclass
from email.message import EmailMessage
import os
import smtplib
import ssl


@dataclass(frozen=True)
class SMTPSettings:
    """Non-secret connection settings loaded from environment variables."""

    host: str
    port: int
    sender: str
    username: str | None
    password: str | None
    use_ssl: bool
    outlook: bool = False


class EmailNotConfigured(Exception):
    """Required SMTP settings are missing or invalid."""


def get_smtp_settings() -> SMTPSettings:
    """Load and validate SMTP settings without exposing credential values."""
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    username = os.getenv("SMTP_USERNAME", "").strip() or None
    password = os.getenv("SMTP_PASSWORD", "") or None
    outlook = os.getenv("SMTP_AUTH_MODE", "password").strip().lower() == "outlook"
    if outlook and (host.lower() != "smtp-mail.outlook.com" or not os.getenv("OUTLOOK_CLIENT_ID", "").strip()):
        raise EmailNotConfigured
    if not host or not sender or (not outlook and bool(username) != bool(password)):
        raise EmailNotConfigured

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError as error:
        raise EmailNotConfigured from error

    return SMTPSettings(
        host=host,
        port=port,
        sender=sender,
        outlook=outlook,
        username=username,
        password=password,
        use_ssl=os.getenv("SMTP_USE_SSL", "false").strip().casefold() in {"1", "true", "yes"},
    )


def send_password_reset_email(settings: SMTPSettings, recipient: str, code: str) -> None:
    """Send a short-lived reset code using SSL or SMTP STARTTLS."""
    message = EmailMessage()
    message["Subject"] = "Your Retrieve password reset code"
    message["From"] = settings.sender
    message["To"] = recipient
    message.set_content(
        "We received a request to reset the password for this Retrieve account.\n\n"
        f"Your one-time code is: {code}\n\n"
        "The code expires in 10 minutes and can only be used once. If you did not request it, "
        "you can ignore this email."
    )

    _send_message(settings, message)


def send_email_verification_email(settings: SMTPSettings, recipient: str, code: str) -> None:
    """Send the verification code needed to activate a new campus account."""
    message = EmailMessage()
    message["Subject"] = "Verify your Retrieve email address"
    message["From"] = settings.sender
    message["To"] = recipient
    message.set_content(
        "Welcome to Retrieve, Bennett University's Lost & Found portal.\n\n"
        f"Your email verification code is: {code}\n\n"
        "The code expires in 10 minutes and can only be used once. If you did not create a Retrieve account, "
        "you can ignore this email."
    )

    _send_message(settings, message)


def send_notification_email(settings: SMTPSettings, recipient: str) -> None:
    """Send a generic private-update notice without item or ownership evidence."""
    message = EmailMessage()
    message["Subject"] = "Retrieve: you have a new account update"
    message["From"] = settings.sender
    message["To"] = recipient
    message.set_content(
        "There is a new update about an item report in your Retrieve account.\n\n"
        "Sign in to Retrieve to review the details. This email does not include item ownership evidence.\n"
        "If you did not expect this message, you can ignore it."
    )
    _send_message(settings, message)


def _send_message(settings: SMTPSettings, message: EmailMessage) -> None:
    """Deliver one prepared message using encrypted SMTP."""
    context = ssl.create_default_context()
    if settings.use_ssl:
        smtp = smtplib.SMTP_SSL(settings.host, settings.port, timeout=12, context=context)
    else:
        smtp = smtplib.SMTP(settings.host, settings.port, timeout=12)

    with smtp:
        if not settings.use_ssl:
            smtp.starttls(context=context)
        if settings.outlook:
            from .outlook import access_token

            token = access_token(settings.sender)
            auth = f"user={settings.sender}\x01auth=Bearer {token}\x01\x01"
            smtp.auth("XOAUTH2", lambda challenge=None: auth if challenge is None else "")
        elif settings.username and settings.password:
            smtp.login(settings.username, settings.password)
        smtp.send_message(message)
