"""Helpers for creating verified campus accounts in API tests."""

from fastapi.testclient import TestClient


def register_and_verify(client: TestClient, payload: dict) -> dict:
    """Register through the real API and submit the captured mock email OTP."""
    response = client.post("/api/auth/register", json=payload)
    if response.status_code == 202:
        recipient = str(payload["email"]).strip().lower()
        mailbox: dict[str, str] = client._verification_mailbox
        code = mailbox.pop(recipient)
        verification = client.post(
            "/api/auth/verify-email",
            json={"email": recipient, "otp": code},
        )
        assert verification.status_code == 200, verification.text
    return response.json()
