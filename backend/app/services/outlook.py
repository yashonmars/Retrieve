"""Connect a personal Outlook mailbox and refresh its SMTP access automatically."""

import os
from pathlib import Path

from dotenv import load_dotenv


SMTP_SCOPE = ["https://outlook.office.com/SMTP.Send"]


def _client():
    from msal import PublicClientApplication
    from msal_extensions import PersistedTokenCache, build_encrypted_persistence

    client_id = os.environ.get("OUTLOOK_CLIENT_ID", "").strip()
    if not client_id:
        raise ValueError("Set OUTLOOK_CLIENT_ID in backend/.env first.")
    cache_dir = Path.home() / ".findly"
    cache_dir.mkdir(mode=0o700, exist_ok=True)
    persistence = build_encrypted_persistence(str(cache_dir / "outlook.cache"))
    return PublicClientApplication(
        client_id,
        authority="https://login.microsoftonline.com/consumers",
        token_cache=PersistedTokenCache(persistence),
        timeout=12,
    )


def access_token(sender: str) -> str:
    client = _client()
    for account in client.get_accounts(username=sender):
        result = client.acquire_token_silent(SMTP_SCOPE, account=account)
        if result and result.get("access_token"):
            return result["access_token"]
    raise RuntimeError("Reconnect the configured Outlook mailbox.")


def connect() -> None:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    sender = os.environ["SMTP_FROM_EMAIL"].strip()
    client = _client()
    result = client.acquire_token_interactive(
        scopes=SMTP_SCOPE, login_hint=sender, prompt="select_account",
    )
    if "access_token" not in result or not client.get_accounts(username=sender):
        raise SystemExit("Authorization incomplete. Select the configured Retrieve mailbox.")
    print("Retrieve mailbox authorized. Restart the API to load the mail settings.")


if __name__ == "__main__":
    connect()
