# SMTP email setup

Retrieve sends registration verification and password-reset codes through the existing FastAPI service. Optional match, claim, handover, and recovery emails use the in-app notification preferences. Account-security emails, such as a password-change notice, remain enabled even when optional email notifications are off.

## 1. Prepare the Retrieve Gmail sender

Use the dedicated mailbox `retrieve.lostfound@gmail.com` as the sender. In the Google Account security settings:

1. Enable 2-Step Verification for that mailbox.
2. Create an App Password for Retrieve.
3. Copy the generated App Password into the backend environment. Use this App Password instead of the normal Gmail sign-in password.

Google may change the names and locations of these account screens. App Passwords are only available when the account meets Google's current eligibility requirements.

## 2. Configure the backend

Copy `backend/.env.example` to `backend/.env` and set a private JWT secret and the SMTP values:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=retrieve.lostfound@gmail.com
SMTP_PASSWORD=<Google App Password>
SMTP_FROM_EMAIL=retrieve.lostfound@gmail.com
SMTP_FROM_NAME=Retrieve
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_TIMEOUT=15
SMTP_ENABLED=true
SKIP_SIGNUP_OTP=false
```

`SMTP_USE_TLS=true` uses SMTP STARTTLS, which is the normal Gmail port 587 setup. `SMTP_USE_SSL=true` selects implicit TLS, usually on port 465; do not enable both options at the same time. `SMTP_TIMEOUT` is in seconds. `SMTP_ENABLED=false` disables all email delivery. The code also accepts another SMTP host with compatible credentials. The existing Outlook OAuth mode remains available for local setups that already configured it.

Keep the real App Password only in `backend/.env` or your hosting provider's secret manager. Do not put it in the frontend, commit it, paste it into screenshots, or include it in support messages. The repository ignores `.env` files.

Restart FastAPI after changing SMTP settings:

```powershell
backend/.venv/Scripts/python -m uvicorn backend.main:app --reload --env-file backend/.env
```

## 3. Test delivery manually

This command sends a real message to the mailbox you provide. Use an address you control:

```powershell
backend/.venv/Scripts/python -m backend.app.email_test your-address@example.com
```

The command reports a safe error category only. It does not print SMTP credentials or raw provider responses. Also test signup at `/register`, submit the code at `/verify-email`, then try `/forgot-password`. Codes expire after 10 minutes, allow five guesses, and have a 60-second resend cooldown. If the first signup email fails, Retrieve leaves the account unverified and the verification page shows a resend option.

## 4. Admin status and test email

An authenticated Admin can open `/admin/settings`. Retrieve checks whether SMTP can connect, negotiate encryption, and authenticate. Admins can send a test message only to the email address on their own verified Admin account. The endpoint is limited to three sends per hour. The page shows masked recipient hints, delivery status, message type, timestamps, and sanitized error codes; it never returns credentials or OTPs. Operational mail logs keep the latest 200 send outcomes in memory. Admin test-email events are also recorded in the database audit log. Staff and campus accounts receive `403` from the email-management endpoints.

The SMTP connection check happens when the Admin settings panel loads. Actual test mail and notification delivery are separate actions.

## 5. Email and account security behavior

- Verification and reset codes are cryptographically random, stored as keyed digests, single-use, valid for 10 minutes, and limited to five attempts.
- Resend requests wait 60 seconds and sensitive endpoints have account/IP rate limits.
- Production ignores `SKIP_SIGNUP_OTP=true`; email verification remains required.
- Reset responses do not reveal whether an account exists. A failed delivery deletes the pending reset code so a later request can retry.
- Password reset and password change invalidate old access tokens. A password-change notice is sent after the password update; delivery failure cannot undo the update.
- Optional email notifications respect user preferences, use generic event text, are de-duplicated, and cannot interrupt a report, claim, or handover operation.
- HTML templates escape variable content and include a plain-text alternative. Ownership evidence and passwords are never included.

## 6. Production configuration

Set these values on the FastAPI host, not Vercel's browser environment: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_USE_TLS`, `SMTP_USE_SSL`, `SMTP_TIMEOUT`, and `SMTP_ENABLED`. Keep `SKIP_SIGNUP_OTP=false`. Use HTTPS for the app and the exact `FRONTEND_ORIGIN`. Restart/redeploy the backend after updating secrets, then use Admin settings to inspect SMTP availability and send an Admin-only test message.

SMTP sending is synchronous SMTP work run through bounded retries. Optional event mail runs in the existing process-local thread pool. Operational mail logs clear on backend restart, while Admin test-email audit events remain in SQLite. This is appropriate for the current single-instance SQLite deployment shape; a multi-instance production service should move delivery and its status log to a durable queue and shared store.

## Troubleshooting

| Safe error code | Check |
| --- | --- |
| `not_configured` | SMTP is disabled, a required value is blank, or Gmail credentials are missing. |
| `authentication_failed` | Confirm the sender address and Google App Password; do not use the normal Google password. |
| `connection_failed` | Check DNS, outbound port access, firewall rules, hostname, and port. |
| `tls_connection_failed` / `tls_not_supported` | Use `SMTP_USE_TLS=true`, `SMTP_USE_SSL=false`, port 587, or the provider's supported encryption mode. |
| `provider_temporarily_unavailable` | Wait, then retry. A provider may be throttling mail. |
| `recipient_rejected` | Confirm the test mailbox address is valid and reachable. |
| `provider_rejected_request` | Review provider SMTP settings; Retrieve does not show the raw response to Admins. |

Check spam/junk folders. Do not repeatedly request codes; resend cooldown and rate limits apply.
