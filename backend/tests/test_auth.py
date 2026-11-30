"""API checks for registration, login, protected reports, and user roles."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.app.auth import hash_password
from backend.app.database import Base, get_db, initialize_database
from backend.app.models import Report, User
from backend.app.routes import reports as report_routes
from backend.tests.helpers import register_and_verify


@pytest.fixture
def client(monkeypatch, tmp_path, verification_mailbox):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-that-is-at-least-32-characters")
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "engine", test_engine)
    monkeypatch.setattr(report_routes, "FOUND_UPLOAD_DIR", tmp_path / "found_items")
    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        test_client._verification_mailbox = verification_mailbox
        with TestingSessionLocal() as db:
            db.add(User(name="Main Admin", email="yashonmars@gmail.com", password_hash=hash_password("test-admin-password"), role="MAIN_ADMIN"))
            db.commit()
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def register(client: TestClient, role: str, email: str):
    payload = {"name": f"Test {role.title()}", "email": email, "password": "findly-password-123", "role": role}
    return register_and_verify(client, payload)


def login(client: TestClient, email: str, account_type: str = "CAMPUS_USER") -> str:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": "findly-password-123", "account_type": account_type},
    )
    assert response.status_code == 200
    assert "password_hash" not in response.json()
    return response.json()["access_token"]


def test_registration_and_duplicate_email(client: TestClient):
    response = register(client, "CAMPUS_USER", "Student@example.com")
    assert response["message"].startswith("Account created.")
    duplicate = client.post("/api/auth/register", json={"name": "Test", "email": "student@example.com", "password": "findly-password-123", "role": "CAMPUS_USER"})
    assert duplicate.status_code == 409


def test_signup_requires_valid_email_code_before_login(client: TestClient, verification_mailbox):
    email = "verify-me@example.test"
    registered = client.post("/api/auth/register", json={"name": "Verify Me", "email": email, "password": "findly-password-123"})
    assert registered.status_code == 202
    assert "password_hash" not in registered.json()
    assert client.post("/api/auth/login", json={"email": email, "password": "findly-password-123"}).status_code == 403
    wrong_code = "111111" if verification_mailbox[email] != "111111" else "222222"
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": wrong_code}).status_code == 400
    verified = client.post("/api/auth/verify-email", json={"email": email, "otp": verification_mailbox[email]})
    assert verified.status_code == 200
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": verification_mailbox[email]}).status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": "findly-password-123"}).status_code == 200


def test_successful_login_returns_bearer_token(client: TestClient):
    register(client, "CAMPUS_USER", "login@example.com")
    response = client.post("/api/auth/login", json={"email": "login@example.com", "password": "findly-password-123"})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["user"]["role"] == "CAMPUS_USER"
    assert "password_hash" not in response.json()["user"]
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    profile = client.get("/api/auth/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "login@example.com"
    assert "password_hash" not in profile.json()


def test_admin_token_is_invalidated_after_auth_version_changes(client: TestClient):
    login_response = client.post(
        "/api/auth/login",
        json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"},
    )
    assert login_response.status_code == 200
    headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    assert client.get("/api/admin/dashboard", headers=headers).status_code == 200

    with Session(main.engine) as db:
        admin = db.scalar(select(User).where(User.email == "yashonmars@gmail.com"))
        assert admin is not None
        admin.auth_version += 1  # Same invalidation performed by password reset.
        db.commit()

    assert client.get("/api/admin/dashboard", headers=headers).status_code == 403


def test_wrong_password_is_rejected(client: TestClient):
    register(client, "CAMPUS_USER", "wrong-password@example.com")
    response = client.post("/api/auth/login", json={"email": "wrong-password@example.com", "password": "not-the-password"})
    assert response.status_code == 401


def test_protected_reports_require_login(client: TestClient):
    assert client.get("/api/reports/my").status_code == 401


def test_campus_user_can_create_lost_report(client: TestClient):
    register(client, "CAMPUS_USER", "student@example.com")
    token = login(client, "student@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"item_name": "Blue notebook", "location": "Library"}
    lost_response = client.post("/api/reports/lost", json=payload, headers=headers)
    assert lost_response.status_code == 201
    assert client.get("/api/reports/my", headers=headers).json()[0]["type"] == "LOST"
    assert client.post(
        "/api/reports/found", data=payload,
        files={"image": ("item.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, "image/png")},
        headers=headers,
    ).status_code == 201


def test_campus_user_can_create_found_report(client: TestClient):
    register(client, "CAMPUS_USER", "student@example.com")
    token = login(client, "student@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"item_name": "Black umbrella", "location": "Student centre"}
    found_response = client.post(
        "/api/reports/found", data=payload,
        files={"image": ("item.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, "image/png")},
        headers=headers,
    )
    assert found_response.status_code == 201
    assert client.get("/api/reports/my", headers=headers).json()[0]["type"] == "FOUND"
    assert client.post("/api/reports/lost", json=payload, headers=headers).status_code == 201


def test_staff_can_view_all_reports(client: TestClient):
    admin = client.post("/api/auth/login", json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"}).json()
    assert client.post("/api/admin/staff", json={"name": "Office Staff", "email": "staff@example.com", "password": "findly-password-123"}, headers={"Authorization": f"Bearer {admin['access_token']}"}).status_code == 201
    token = login(client, "staff@example.com", "STAFF")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/staff/reports", headers=headers).status_code == 200
    assert client.post("/api/reports/lost", json={"item_name": "A key", "location": "Hall"}, headers=headers).status_code == 403


def test_public_registration_rejects_staff_role(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json={"name": "Staff Member", "email": "no-code@example.com", "password": "findly-password-123", "role": "STAFF"},
    )
    assert response.status_code == 422


def test_old_guest_users_are_kept_when_auth_columns_are_added():
    old_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with old_engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, created_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO users (id, name, created_at) VALUES (1, 'Earlier reporter', CURRENT_TIMESTAMP)"
        ))
        connection.execute(text(
            "CREATE TABLE reports (id INTEGER PRIMARY KEY, report_type VARCHAR(10) NOT NULL, "
            "item_name VARCHAR(120) NOT NULL, category VARCHAR(80), color VARCHAR(80), "
            "description TEXT, location VARCHAR(180) NOT NULL, item_date DATETIME, "
            "status VARCHAR(30) NOT NULL, user_id INTEGER, created_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO reports (id, report_type, item_name, location, status, user_id, created_at) "
            "VALUES (1, 'lost', 'Old keys', 'Library', 'open', 1, CURRENT_TIMESTAMP)"
        ))

    initialize_database(old_engine)
    with Session(old_engine) as db:
        old_user = db.scalar(select(User).where(User.id == 1))
        assert old_user is not None
        assert old_user.name == "Earlier reporter"
        assert old_user.email is None
        assert old_user.password_hash is None
        assert old_user.role == "CAMPUS_USER"
        old_report = db.scalar(select(Report).where(Report.id == 1))
        assert old_report is not None
        assert old_report.type == "LOST"
        assert old_report.status == "OPEN"
        assert old_report.updated_at is not None
    assert "reports" in inspect(old_engine).get_table_names()
    old_engine.dispose()


def test_signup_can_skip_email_code_when_explicitly_enabled_in_production(client, monkeypatch, verification_mailbox):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SKIP_SIGNUP_OTP", "true")
    credentials = {"email": "preview@example.org", "password": "preview-password"}
    response = client.post("/api/auth/register", json={**credentials, "name": "Preview User", "role": "CAMPUS_USER"})
    assert response.status_code == 202
    assert response.json()["verification_required"] is False
    assert not verification_mailbox
    assert client.post("/api/auth/login", json=credentials).status_code == 200


def test_signup_otp_remains_required_when_skip_flag_is_false(client, monkeypatch, verification_mailbox):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SKIP_SIGNUP_OTP", "false")
    email = "otp-still-required@example.test"
    registered = client.post("/api/auth/register", json={"name": "OTP Required", "email": email, "password": "findly-password-123"})
    assert registered.status_code == 202
    assert registered.json()["verification_required"] is True
    assert client.post("/api/auth/login", json={"email": email, "password": "findly-password-123"}).status_code == 403
