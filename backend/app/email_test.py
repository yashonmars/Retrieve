"""Send a real SMTP test message from a configured local backend environment.

Run from the repository root with:
    python -m backend.app.email_test your-verified-address@example.com
"""

import argparse
from pathlib import Path

from dotenv import load_dotenv

from .services.email import EmailNotConfigured, get_smtp_settings, send_test_email, smtp_error_code


def main() -> int:
    backend_env = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(backend_env)
    parser = argparse.ArgumentParser(description="Send a real Retrieve SMTP test email.")
    parser.add_argument("recipient", help="A mailbox you control for the delivery check")
    recipient = parser.parse_args().recipient
    try:
        settings = get_smtp_settings()
        send_test_email(settings, recipient)
    except EmailNotConfigured:
        print("SMTP is not configured. Set the required SMTP values in backend/.env.")
        return 1
    except Exception as error:
        print(f"SMTP test failed ({smtp_error_code(error)}). Check backend/.env and provider settings.")
        return 1
    print("SMTP test email sent. Check the recipient inbox and spam folder.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
