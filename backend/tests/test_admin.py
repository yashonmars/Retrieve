"""Security and core-feature checks for the platform-owner APIs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.app.auth import hash_password
from backend.app.database import Base, get_db, initialize_database
from backend.app.models import User
from backend.tests.helpers import register_and_verify


@pytest.fixture
def client(monkeypatch, verification_mailbox):
    monkeypatch.setenv("JWT_SECRET_KEY", "admin-test-secret-that-is-at-least-32-characters-long")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "engine", engine)
    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        test_client._verification_mailbox = verification_mailbox
        with sessions() as db:
            db.add_all([
                User(name="Owner", email="yashonmars@gmail.com", password_hash=hash_password("owner-password"), role="MAIN_ADMIN"),
                User(name="Secondary", email="omyadav120910@gmail.com", password_hash=hash_password("secondary-password"), role="SECONDARY_ADMIN"),
            ])
            db.commit()
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def create_account(client: TestClient, role: str, email: str) -> dict:
    if role == "STAFF":
        created = client.post("/api/admin/staff", json={"name": role.title(), "email": email, "password": "campus-password-123"}, headers=owner_headers(client))
        assert created.status_code == 201
        password = "campus-password-123"
    else:
        payload = {"name": role.title(), "email": email, "password": "campus-password", "role": role}
        register_and_verify(client, payload)
        password = "campus-password"
    logged_in = client.post("/api/auth/login", json={"email": email, "password": password, "account_type": role if role == "STAFF" else "CAMPUS_USER"})
    assert logged_in.status_code == 200
    return logged_in.json()


def owner_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "yashonmars@gmail.com", "password": "owner-password", "account_type": "ADMIN"},
    )
    assert response.status_code == 200
    assert "password_hash" not in response.json()["user"]
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_admin_smtp_status_and_test_email_only_target_verified_admin(client, monkeypatch):
    from types import SimpleNamespace

    from backend.app.routes import admin as admin_routes

    monkeypatch.setattr(admin_routes, "get_smtp_settings", lambda: SimpleNamespace(sender="retrieve.lostfound@gmail.com"))
    monkeypatch.setattr(admin_routes, "check_smtp_connection", lambda _settings: None)
    sent_to = []
    monkeypatch.setattr(admin_routes, "send_test_email", lambda _settings, recipient: sent_to.append(recipient))

    assert client.get("/api/admin/email/status").status_code == 403
    campus = create_account(client, "CAMPUS_USER", "smtp-campus@example.test")
    campus_headers = {"Authorization": f"Bearer {campus['access_token']}"}
    assert client.get("/api/admin/email/status", headers=campus_headers).status_code == 403
    assert client.post("/api/admin/email/test", headers=campus_headers).status_code == 403

    headers = owner_headers(client)
    status_response = client.get("/api/admin/email/status", headers=headers)
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "READY"
    assert status_response.json()["sender_email"] == "retrieve.lostfound@gmail.com"
    assert "password" not in status_response.text.lower()

    sent = client.post("/api/admin/email/test", headers=headers)
    assert sent.status_code == 200
    assert sent.json()["status"] == "SENT"
    assert sent_to == ["yashonmars@gmail.com"]
    logged = client.get("/api/admin/email/status", headers=headers).json()
    assert logged["last_test_status"] == "SENT"
    assert logged["delivery_logs"][0]["status"] == "SENT"
    assert "y***@gmail.com" in logged["delivery_logs"][0]["summary"]


def test_admin_smtp_test_sanitizes_errors_and_is_rate_limited(client, monkeypatch):
    from types import SimpleNamespace
    import smtplib

    from backend.app.routes import admin as admin_routes

    monkeypatch.setattr(admin_routes, "get_smtp_settings", lambda: SimpleNamespace(sender="retrieve.lostfound@gmail.com"))
    monkeypatch.setattr(admin_routes, "check_smtp_connection", lambda _settings: None)
    monkeypatch.setattr(
        admin_routes,
        "send_test_email",
        lambda *_args: (_ for _ in ()).throw(smtplib.SMTPAuthenticationError(535, b"private app password")),
    )
    headers = owner_headers(client)
    failed = client.post("/api/admin/email/test", headers=headers)
    assert failed.status_code == 502
    assert "private app password" not in failed.text
    status_response = client.get("/api/admin/email/status", headers=headers).json()
    assert status_response["last_test_status"] == "FAILED"
    assert "authentication_failed" in status_response["delivery_logs"][0]["summary"]
    assert "y***@gmail.com" in status_response["delivery_logs"][0]["summary"]
    assert "yashonmars@gmail.com" not in status_response["delivery_logs"][0]["summary"]

    monkeypatch.setattr(admin_routes, "send_test_email", lambda *_args: None)
    assert client.post("/api/admin/email/test", headers=headers).status_code == 200
    assert client.post("/api/admin/email/test", headers=headers).status_code == 200
    assert client.post("/api/admin/email/test", headers=headers).status_code == 429


def test_admin_apis_reject_anonymous_campus_and_staff(client: TestClient):
    assert client.get("/api/admin/dashboard").status_code == 403
    campus = create_account(client, "CAMPUS_USER", "campus@example.test")
    staff = create_account(client, "STAFF", "staff@example.test")
    assert client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {campus['access_token']}"}).status_code == 403
    assert client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {staff['access_token']}"}).status_code == 403


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/admin/dashboard", None),
        ("GET", "/api/admin/users", None),
        ("PATCH", "/api/admin/users/1", {"is_active": False}),
        ("GET", "/api/admin/reports", None),
        ("PATCH", "/api/admin/reports/1/status", {"status": "OPEN"}),
        ("GET", "/api/admin/matches", None),
        ("PATCH", "/api/admin/matches/1/2", {"status": "POTENTIAL"}),
        ("GET", "/api/admin/claims", None),
        ("PATCH", "/api/admin/claims/1", {"status": "PENDING"}),
        ("GET", "/api/admin/analytics", None),
        ("GET", "/api/admin/activity", None),
        ("GET", "/api/admin/settings", None),
    ],
)
def test_every_admin_api_requires_owner_role(client: TestClient, method: str, path: str, payload: dict | None):
    campus = create_account(client, "CAMPUS_USER", "campus@example.test")
    staff = create_account(client, "STAFF", "staff@example.test")
    assert client.request(method, path, json=payload).status_code == 403
    for account in (campus, staff):
        result = client.request(
            method,
            path,
            json=payload,
            headers={"Authorization": f"Bearer {account['access_token']}"},
        )
        assert result.status_code == 403


def test_public_registration_cannot_create_admin_and_admin_can_sign_in(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json={"name": "Fake Owner", "email": "fake@example.test", "password": "campus-password", "role": "ADMIN"},
    )
    assert response.status_code == 422
    headers = owner_headers(client)
    dashboard = client.get("/api/admin/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["total_users"] == 2
    owner = client.get("/api/admin/users?role=MAIN_ADMIN", headers=headers).json()[0]
    assert client.patch(f"/api/admin/users/{owner['id']}", json={"is_active": False}, headers=headers).status_code == 403


def test_exact_two_admins_and_secondary_limits(client: TestClient):
    main_headers = owner_headers(client)
    secondary_login = client.post("/api/auth/login", json={"email": "omyadav120910@gmail.com", "password": "secondary-password", "account_type": "ADMIN"})
    assert secondary_login.status_code == 200
    secondary_headers = {"Authorization": f"Bearer {secondary_login.json()['access_token']}"}
    assert client.get("/api/admin/users", headers=secondary_headers).status_code == 200
    assert client.get("/api/admin/admin-management", headers=secondary_headers).status_code == 403
    assert client.patch("/api/admin/admin-management/secondary", json={"is_active": False}, headers=secondary_headers).status_code == 403
    main_user = client.get("/api/admin/users?role=MAIN_ADMIN", headers=main_headers).json()[0]
    assert client.patch(f"/api/admin/users/{main_user['id']}", json={"is_active": False}, headers=main_headers).status_code == 403
    assert client.post("/api/auth/register", json={"name": "Third Admin", "email": "third@example.test", "password": "campus-password", "role": "ADMIN"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "Public Staff", "email": "public-staff@example.test", "password": "campus-password", "role": "STAFF"}).status_code == 422
    assert client.post("/api/admin/admin-management", json={"email": "third@example.test"}, headers=main_headers).status_code == 405
    assert client.patch("/api/admin/settings", json={"campus_registration_enabled": False}, headers=secondary_headers).status_code == 403
    assert client.get("/api/admin/notifications", headers=secondary_headers).status_code == 403
    deactivated = client.patch("/api/admin/admin-management/secondary", json={"is_active": False}, headers=main_headers)
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False
    assert client.patch("/api/admin/admin-management/secondary", json={"is_active": True}, headers=main_headers).status_code == 200


def test_database_rejects_another_admin_identity():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        db.add(User(name="Third Admin", email="third@example.test", password_hash="hashed", role="MAIN_ADMIN"))
        with pytest.raises(IntegrityError):
            db.flush()
    with Session(engine) as db:
        db.add(User(name="Missing Email Admin", email=None, password_hash="hashed", role="MAIN_ADMIN"))
        with pytest.raises(IntegrityError):
            db.flush()
    engine.dispose()


def test_staff_and_admin_login_portals_are_separate_and_apis_return_403(client: TestClient):
    campus = create_account(client, "CAMPUS_USER", "campus-portal@example.test")
    staff = create_account(client, "STAFF", "staff-portal@example.test")
    campus_headers = {"Authorization": f"Bearer {campus['access_token']}"}
    staff_headers = {"Authorization": f"Bearer {staff['access_token']}"}
    assert client.get("/api/staff/dashboard").status_code == 403
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/staff/dashboard", headers=campus_headers).status_code == 403
    assert client.get("/api/admin/dashboard", headers=campus_headers).status_code == 403
    assert client.get("/api/admin/dashboard", headers=staff_headers).status_code == 403
    assert client.post("/api/auth/login", json={"email": "staff-portal@example.test", "password": "campus-password-123", "account_type": "CAMPUS_USER"}).status_code == 403


def test_staff_match_claim_evidence_and_handover_flow(client: TestClient):
    staff_user = client.post("/api/admin/staff", json={"name": "Office Staff", "email": "operations@example.test", "password": "office-password-123"}, headers=owner_headers(client))
    assert staff_user.status_code == 201
    staff_login = client.post("/api/auth/login", json={"email": "operations@example.test", "password": "office-password-123", "account_type": "STAFF"}).json()
    staff_headers = {"Authorization": f"Bearer {staff_login['access_token']}"}
    finder = create_account(client, "CAMPUS_USER", "workflow-finder@example.test")
    claimant = create_account(client, "CAMPUS_USER", "workflow-claimant@example.test")
    found = client.post("/api/reports/found", data={"item_name": "Silver water bottle", "category": "Drinkware", "color": "Silver", "location": "Library"}, files={"image": ("bottle.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, "image/png")}, headers={"Authorization": f"Bearer {finder['access_token']}"})
    lost = client.post("/api/reports/lost", json={"item_name": "Silver water bottle", "category": "Drinkware", "color": "Silver", "location": "Classroom"}, headers={"Authorization": f"Bearer {claimant['access_token']}"})
    assert found.status_code == 201 and lost.status_code == 201
    suggestions = client.get("/api/staff/matches", headers=staff_headers)
    assert suggestions.status_code == 200 and suggestions.json()
    match = suggestions.json()[0]
    assert client.patch(f"/api/staff/matches/{match['lost_report_id']}/{match['found_report_id']}", json={"status": "CONFIRMED"}, headers=staff_headers).status_code == 200
    claim = client.post("/api/claims", json={"report_id": found.json()["id"], "message": "I can identify the sticker on the bottle."}, headers={"Authorization": f"Bearer {claimant['access_token']}"})
    assert claim.status_code == 201
    claim_id = claim.json()["id"]
    assert client.post(f"/api/staff/claims/{claim_id}/request-evidence", json={"request": "Describe the sticker color."}, headers=staff_headers).status_code == 200
    assert client.patch(f"/api/claims/{claim_id}/evidence", json={"evidence_response": "It is a blue Bennett University sticker."}, headers={"Authorization": f"Bearer {claimant['access_token']}"}).status_code == 200
    assert client.patch(f"/api/staff/claims/{claim_id}", json={"status": "APPROVED", "review_note": "Sticker and in-person check completed.", "verification_checks": ["ITEM_SPECIFIC_DETAILS_MATCH", "IN_PERSON_CHECK_COMPLETED"]}, headers=staff_headers).status_code == 200
    handover = client.post("/api/staff/items/handover", json={"report_id": found.json()["id"], "claim_id": claim_id, "recipient_name": "Campus_User", "recipient_identity_checked": True, "notes": "Identity checked in person."}, headers=staff_headers)
    assert handover.status_code == 201
    assert client.get(f"/api/reports/{found.json()['id']}", headers=staff_headers).json()["status"] == "RETURNED"


def test_claim_approval_requires_human_checks_and_handover_identity(client: TestClient):
    staff_user = client.post("/api/admin/staff", json={"name": "Office Staff", "email": "verify-claims@example.test", "password": "office-password-123"}, headers=owner_headers(client))
    assert staff_user.status_code == 201
    staff_login = client.post("/api/auth/login", json={"email": "verify-claims@example.test", "password": "office-password-123", "account_type": "STAFF"}).json()
    staff_headers = {"Authorization": f"Bearer {staff_login['access_token']}"}
    finder = create_account(client, "CAMPUS_USER", "verification-finder@example.test")
    claimant = create_account(client, "CAMPUS_USER", "verification-claimant@example.test")
    other = create_account(client, "CAMPUS_USER", "verification-other@example.test")
    found = client.post("/api/reports/found", data={"item_name": "Blue notebook", "category": "Stationery", "location": "Lecture hall"}, headers={"Authorization": f"Bearer {finder['access_token']}"})
    lost = client.post("/api/reports/lost", json={"item_name": "Blue notebook", "category": "Stationery", "location": "Lecture hall"}, headers={"Authorization": f"Bearer {claimant['access_token']}"})
    assert found.status_code == 201 and lost.status_code == 201
    assert client.post(f"/api/reports/{lost.json()['id']}/generate-matches", headers={"Authorization": f"Bearer {claimant['access_token']}"}).status_code == 200
    claim = client.post("/api/claims", json={"report_id": found.json()["id"], "message": "It has my initials inside the cover.", "ownership_details": "My initials are written inside the back cover."}, headers={"Authorization": f"Bearer {claimant['access_token']}"})
    assert claim.status_code == 201
    claim_id = claim.json()["id"]
    personal_claims = client.get("/api/claims/my", headers={"Authorization": f"Bearer {claimant['access_token']}"}).json()
    assert personal_claims[0]["ownership_details"] == "My initials are written inside the back cover."
    assert client.get("/api/claims/my", headers={"Authorization": f"Bearer {other['access_token']}"}).json() == []
    assert "ownership_details" not in client.get(f"/api/reports/{found.json()['id']}", headers={"Authorization": f"Bearer {claimant['access_token']}"}).json()

    claim_url = f"/api/staff/claims/{claim_id}"
    assert client.patch(claim_url, json={"status": "APPROVED", "review_note": "Checked the item details."}, headers=staff_headers).status_code == 422
    assert client.patch(claim_url, json={"status": "APPROVED", "review_note": "Checked the item details.", "verification_checks": ["ITEM_SPECIFIC_DETAILS_MATCH"]}, headers=staff_headers).status_code == 422
    approved = client.patch(claim_url, json={"status": "APPROVED", "review_note": "Checked details and physical item.", "verification_checks": ["ITEM_SPECIFIC_DETAILS_MATCH", "SUPPORTING_EVIDENCE_REVIEWED"]}, headers=staff_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["verification_checks"] == ["ITEM_SPECIFIC_DETAILS_MATCH", "SUPPORTING_EVIDENCE_REVIEWED"]
    assert client.get("/api/staff/claims", headers=staff_headers).json()[0]["ownership_details"] == "My initials are written inside the back cover."

    handover_url = "/api/staff/items/handover"
    base_payload = {"report_id": found.json()["id"], "claim_id": claim_id, "recipient_name": "Campus_User", "recipient_identity_checked": False}
    assert client.post(handover_url, json=base_payload, headers=staff_headers).status_code == 422
    wrong_recipient = {**base_payload, "recipient_name": "Different Person", "recipient_identity_checked": True}
    assert client.post(handover_url, json=wrong_recipient, headers=staff_headers).status_code == 422
    good_handover = {**base_payload, "recipient_identity_checked": True}
    assert client.post(handover_url, json=good_handover, headers=staff_headers).status_code == 201
    assert client.post(handover_url, json=good_handover, headers=staff_headers).status_code == 409


def test_admin_user_controls_report_status_claims_matches_and_logs(client: TestClient):
    campus_a = create_account(client, "CAMPUS_USER", "finder@example.test")
    campus_b = create_account(client, "CAMPUS_USER", "claimant@example.test")
    headers_a = {"Authorization": f"Bearer {campus_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {campus_b['access_token']}"}
    found = client.post(
        "/api/reports/found",
        data={"item_name": "Green umbrella", "category": "Accessories", "color": "Green", "location": "Library"},
        files={"image": ("umbrella.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, "image/png")},
        headers=headers_a,
    )
    lost = client.post(
        "/api/reports/lost",
        json={"item_name": "Green umbrella", "category": "Accessories", "color": "Green", "location": "Classroom"},
        headers=headers_b,
    )
    assert found.status_code == 201
    assert lost.status_code == 201
    assert client.post(f"/api/reports/{lost.json()['id']}/generate-matches", headers=headers_b).status_code == 200
    claim = client.post(
        "/api/claims",
        json={"report_id": found.json()["id"], "message": "It has my name tag on the handle."},
        headers=headers_b,
    )
    assert claim.status_code == 201
    admin_headers = owner_headers(client)
    assert client.get("/api/admin/matches", headers=admin_headers).json()[0]["lost_report_id"] == lost.json()["id"]
    reviewed_match = client.patch(
        f"/api/admin/matches/{lost.json()['id']}/{found.json()['id']}",
        json={"status": "CONFIRMED"},
        headers=admin_headers,
    )
    assert reviewed_match.status_code == 200
    assert reviewed_match.json()["review_status"] == "CONFIRMED"
    # Registration keeps the exact submitted display name: `Campus_User`.
    assert client.get("/api/admin/claims", headers=admin_headers).json()[0]["claimant_name"] == "Campus_User"
    reviewed = client.patch(
        f"/api/admin/claims/{claim.json()['id']}",
        json={"status": "UNDER_REVIEW", "review_note": "Staff should compare the claim evidence."},
        headers=admin_headers,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "UNDER_REVIEW"
    changed = client.patch(
        f"/api/admin/reports/{found.json()['id']}/status",
        json={"status": "RETURNED"},
        headers=admin_headers,
    )
    assert changed.status_code == 422
    assert client.get(f"/api/reports/{found.json()['id']}", headers=admin_headers).json()["status"] != "RETURNED"
    assert client.get("/api/admin/dashboard", headers=admin_headers).json()["successful_returns"] == 0
    users = client.get("/api/admin/users?search=finder", headers=admin_headers)
    assert users.status_code == 200
    assert all("password_hash" not in row and "access_token" not in row for row in users.json())
    changed_user = client.patch(
        f"/api/admin/users/{campus_a['user']['id']}",
        json={"role": "STAFF"},
        headers=admin_headers,
    )
    assert changed_user.status_code == 200
    assert changed_user.json()["role"] == "STAFF"
    changed_user = client.patch(
        f"/api/admin/users/{campus_a['user']['id']}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert changed_user.status_code == 200
    assert changed_user.json()["is_active"] is False
    assert client.get("/api/admin/activity", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/settings", headers=admin_headers).json()["database"] == "SQLite"


def test_deactivated_account_cannot_login_or_keep_using_token(client: TestClient):
    campus = create_account(client, "CAMPUS_USER", "disable-me@example.test")
    admin = owner_headers(client)
    user_id = campus["user"]["id"]
    assert client.patch(f"/api/admin/users/{user_id}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get("/api/reports/my", headers={"Authorization": f"Bearer {campus['access_token']}"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "disable-me@example.test", "password": "campus-password"}).status_code == 401


def test_current_users_database_migrates_to_add_owner_role_without_losing_accounts():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, email VARCHAR(320), "
            "password_hash VARCHAR(255), role VARCHAR(16) NOT NULL, campus_affiliation VARCHAR(24), "
            "created_at DATETIME NOT NULL, CONSTRAINT check_user_role CHECK (role IN ('CAMPUS_USER', 'STAFF')))"
        ))
        connection.execute(text(
            "INSERT INTO users (id, name, email, password_hash, role, campus_affiliation, created_at) "
            "VALUES (1, 'Existing member', 'existing@example.test', 'hashed', 'CAMPUS_USER', 'FACULTY', CURRENT_TIMESTAMP)"
        ))
    initialize_database(engine)
    with Session(engine) as db:
        member = db.scalar(select(User).where(User.id == 1))
        assert member is not None and member.name == "Existing member" and member.role == "CAMPUS_USER"
        owner = User(name="New owner", email="yashonmars@gmail.com", password_hash="hashed", role="MAIN_ADMIN")
        db.add(owner)
        db.commit()
        assert owner.id is not None
    engine.dispose()
