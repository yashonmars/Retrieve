"""API tests for owner report privacy and the Staff reporting workflow."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import text

from backend import main
from backend.app.auth import hash_password
from backend.app.database import Base, get_db
from backend.app.models import User
from backend.app.routes import ai as ai_routes
from backend.app.routes import reports as report_routes
from backend.app.schemas_ai import FieldConfidence, FoundImageAnalysis
from backend.tests.helpers import register_and_verify

PNG_IMAGE = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24


@pytest.fixture
def client(monkeypatch, tmp_path, verification_mailbox):
    monkeypatch.setenv("JWT_SECRET_KEY", "report-test-secret-that-is-at-least-32-characters")
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = test_sessions()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "engine", test_engine)
    monkeypatch.setattr(report_routes, "FOUND_UPLOAD_DIR", tmp_path / "found_items")
    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        test_client._verification_mailbox = verification_mailbox
        with test_sessions() as db:
            db.add(User(name="Main Admin", email="yashonmars@gmail.com", password_hash=hash_password("test-admin-password"), role="MAIN_ADMIN"))
            db.commit()
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def create_account(client: TestClient, role: str, email: str) -> str:
    if role == "STAFF":
        owner = client.post("/api/auth/login", json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"}).json()
        created = client.post("/api/admin/staff", json={"name": f"Test {role.title()}", "email": email, "password": "findly-test-password"}, headers={"Authorization": f"Bearer {owner['access_token']}"})
        assert created.status_code == 201
    else:
        payload = {"name": f"Test {role.title()}", "email": email, "password": "findly-test-password", "role": role}
        register_and_verify(client, payload)
    response = client.post("/api/auth/login", json={"email": email, "password": "findly-test-password", "account_type": "STAFF" if role == "STAFF" else "CAMPUS_USER"})
    assert response.status_code == 200
    return response.json()["access_token"]


def lost_payload():
    return {
        "item_name": "Blue water bottle",
        "category": "Drinkware",
        "brand": "Klean Kanteen",
        "color": "Blue",
        "description": "Small sticker on the side",
        "location": "Library, second floor",
        "date_time": "2026-10-01T10:30:00+05:30",
        "image_url": "https://example.com/bottle.jpg",
    }


def found_form_payload():
    payload = lost_payload()
    payload.pop("image_url")
    return payload


def post_found(client: TestClient, token: str, payload: dict | None = None, image: bytes = PNG_IMAGE,
               content_type: str = "image/png", filename: str = "found-item.png"):
    return client.post(
        "/api/reports/found",
        data=payload or found_form_payload(),
        files={"image": (filename, image, content_type)},
        headers={"Authorization": f"Bearer {token}"},
    )


def test_loster_creates_lost_report_and_finder_creates_found_report(client: TestClient):
    loster_token = create_account(client, "CAMPUS_USER", "loster-reports@example.com")
    finder_token = create_account(client, "CAMPUS_USER", "finder-reports@example.com")
    lost_response = client.post(
        "/api/reports/lost", json=lost_payload(), headers={"Authorization": f"Bearer {loster_token}"}
    )
    found_response = post_found(client, finder_token)

    assert lost_response.status_code == 201
    assert lost_response.json()["type"] == "LOST"
    assert lost_response.json()["status"] == "OPEN"
    assert lost_response.json()["brand"] == "Klean Kanteen"
    assert lost_response.json()["image_url"] == "https://example.com/bottle.jpg"
    assert found_response.status_code == 201
    assert found_response.json()["type"] == "FOUND"
    assert found_response.json()["image_url"] == f"/api/reports/{found_response.json()['id']}/image"
    saved_image = next(report_routes.FOUND_UPLOAD_DIR.iterdir())
    assert saved_image.is_file()
    assert saved_image.read_bytes() == PNG_IMAGE


def test_found_report_saves_finder_reviewed_model_value(client: TestClient):
    finder_token = create_account(client, "CAMPUS_USER", "reviewed-model@example.com")
    response = post_found(client, finder_token, found_form_payload() | {"model": "Series 3, confirmed by Finder"})
    assert response.status_code == 201
    assert response.json()["model"] == "Series 3, confirmed by Finder"


def test_found_photo_requires_report_access_and_is_not_publicly_served(client: TestClient):
    owner_token = create_account(client, "CAMPUS_USER", "photo-owner@example.com")
    other_token = create_account(client, "CAMPUS_USER", "photo-other@example.com")
    staff_token = create_account(client, "STAFF", "photo-staff@example.com")
    admin_token = client.post(
        "/api/auth/login",
        json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"},
    ).json()["access_token"]
    found = post_found(client, owner_token).json()
    image_path = found["image_url"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    assert client.get(image_path).status_code == 401
    owner_image = client.get(image_path, headers=owner_headers)
    assert owner_image.status_code == 200
    assert owner_image.headers["content-type"] == "image/png"
    assert owner_image.content == PNG_IMAGE
    assert client.get(image_path, headers=other_headers).status_code == 404
    assert client.get(image_path, headers=staff_headers).content == PNG_IMAGE
    assert client.get(image_path, headers=admin_headers).content == PNG_IMAGE

    saved_image = next(report_routes.FOUND_UPLOAD_DIR.iterdir())
    assert saved_image.name != "found-item.png"
    assert client.get(f"/uploads/found_items/{saved_image.name}").status_code == 404


def test_users_list_only_their_reports_and_cannot_open_someone_elses_report(client: TestClient):
    owner_token = create_account(client, "CAMPUS_USER", "owner@example.com")
    other_token = create_account(client, "CAMPUS_USER", "other@example.com")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    report = client.post("/api/reports/lost", json=lost_payload(), headers=owner_headers).json()

    own_list = client.get("/api/reports/my?type=LOST", headers=owner_headers)
    other_list = client.get("/api/reports/my", headers=other_headers)
    own_details = client.get(f"/api/reports/{report['id']}", headers=owner_headers)
    private_details = client.get(f"/api/reports/{report['id']}", headers=other_headers)
    assert [item["id"] for item in own_list.json()] == [report["id"]]
    assert other_list.json() == []
    assert own_details.status_code == 200
    assert private_details.status_code == 404


def test_staff_can_filter_all_reports_and_change_status(client: TestClient):
    loster_token = create_account(client, "CAMPUS_USER", "staff-view-lost@example.com")
    finder_token = create_account(client, "CAMPUS_USER", "staff-view-found@example.com")
    staff_token = create_account(client, "STAFF", "report-office@example.com")
    client.post("/api/reports/lost", json=lost_payload(), headers={"Authorization": f"Bearer {loster_token}"})
    post_found(client, finder_token)
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    all_reports = client.get("/api/staff/reports", headers=staff_headers)
    lost_reports = client.get("/api/staff/reports?type=LOST&status=OPEN&search=bottle", headers=staff_headers)
    assert all_reports.status_code == 200
    assert {item["type"] for item in all_reports.json()} == {"LOST", "FOUND"}
    assert len(lost_reports.json()) == 1

    report_id = lost_reports.json()[0]["id"]
    changed = client.patch(
        f"/api/staff/reports/{report_id}/status",
        json={"status": "UNDER_REVIEW"},
        headers=staff_headers,
    )
    assert changed.status_code == 200
    assert changed.json()["status"] == "UNDER_REVIEW"
    assert changed.json()["updated_at"] is not None
    assert any(report["type"] == "FOUND" for report in all_reports.json())

    claim_pending = client.patch(
        f"/api/staff/reports/{report_id}/status",
        json={"status": "CLAIM_PENDING"},
        headers=staff_headers,
    )
    assert claim_pending.status_code == 409
    found_report_id = next(item["id"] for item in all_reports.json() if item["type"] == "FOUND")
    manual_claimed = client.patch(
        f"/api/staff/reports/{found_report_id}/status",
        json={"status": "CLAIMED"},
        headers=staff_headers,
    )
    assert manual_claimed.status_code == 409


def test_required_fields_invalid_values_and_unauthorized_requests_are_rejected(client: TestClient):
    loster_token = create_account(client, "CAMPUS_USER", "validation@example.com")
    headers = {"Authorization": f"Bearer {loster_token}"}
    staff_token = create_account(client, "STAFF", "validation-staff@example.com")
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    assert client.post("/api/reports/lost", json=lost_payload()).status_code == 401
    assert client.get("/api/reports/my").status_code == 401
    assert client.post(
        "/api/reports/found", data=found_form_payload(),
        files={"image": ("found.png", PNG_IMAGE, "image/png")},
    ).status_code == 401
    assert client.post(
        "/api/reports/found", data=found_form_payload(),
        files={"image": ("found.png", PNG_IMAGE, "image/png")}, headers=staff_headers,
    ).status_code == 403
    assert client.post("/api/reports/lost", json={"location": "Library"}, headers=headers).status_code == 422
    assert client.post("/api/reports/lost", json={**lost_payload(), "brand": "x" * 121}, headers=headers).status_code == 422
    assert client.get("/api/staff/reports", headers=headers).status_code == 403
    assert client.patch("/api/staff/reports/1/status", json={"status": "OPEN"}).status_code == 403
    assert client.patch("/api/staff/reports/1/status", json={"status": "NOT_A_STATUS"}, headers=staff_headers).status_code == 422


def test_found_report_photo_is_optional_and_fields_are_still_validated(client: TestClient):
    finder_token = create_account(client, "CAMPUS_USER", "found-validation@example.com")
    headers = {"Authorization": f"Bearer {finder_token}"}
    no_photo = client.post("/api/reports/found", data=found_form_payload(), headers=headers)
    assert no_photo.status_code == 201
    assert no_photo.json()["type"] == "FOUND"
    assert no_photo.json()["image_url"] is None
    invalid_fields = found_form_payload() | {"item_name": "x"}
    assert post_found(client, finder_token, invalid_fields).status_code == 422


def test_found_report_rejects_non_image_file(client: TestClient):
    finder_token = create_account(client, "CAMPUS_USER", "found-type@example.com")
    response = post_found(client, finder_token, image=b"%PDF-1.7 fake document", content_type="application/pdf", filename="item.pdf")
    assert response.status_code == 415


def test_found_report_rejects_image_larger_than_five_mb(client: TestClient):
    finder_token = create_account(client, "CAMPUS_USER", "found-large@example.com")
    contents = b"\x89PNG\r\n\x1a\n" + b"x" * (report_routes.MAX_IMAGE_BYTES + 1)
    response = post_found(client, finder_token, image=contents)
    assert response.status_code == 413


def test_staff_and_admin_can_view_saved_ai_suggestions(client: TestClient, monkeypatch):
    finder_token = create_account(client, "CAMPUS_USER", "ai-visible-finder@example.com")
    staff_token = create_account(client, "STAFF", "ai-visible-staff@example.com")
    admin_token = client.post(
        "/api/auth/login",
        json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"},
    ).json()["access_token"]
    finder_headers = {"Authorization": f"Bearer {finder_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    monkeypatch.setattr(ai_routes, "FOUND_UPLOAD_DIR", report_routes.FOUND_UPLOAD_DIR)

    async def fake_analysis(_contents: bytes, _content_type: str) -> FoundImageAnalysis:
        scores = FieldConfidence(
            item=0.95, category=0.9, color=0.85, brand=0.7, visible_text=0.6,
            characteristics=0.8, description=0.8, model=0.5, distinctive_features=0.8,
        )
        return FoundImageAnalysis(
            item="Water bottle", category="Drinkware", color="Blue", brand="Unknown",
            visible_text="Not detected", characteristics="A silver cap", description="Blue bottle with a silver cap",
            confidence=scores, model="Unknown", distinctive_features=["Silver cap"],
            overall_confidence=0.74, status="analyzed", message="AI suggestions — please review before submitting.",
        )

    monkeypatch.setattr(ai_routes, "analyze_found_image", fake_analysis)
    created = post_found(client, finder_token)
    report_id = created.json()["id"]
    analyzed = client.post(f"/api/reports/{report_id}/analyze-image", headers=finder_headers)
    assert analyzed.status_code == 200

    staff_detail = client.get(f"/api/reports/{report_id}", headers=staff_headers)
    admin_detail = client.get(f"/api/reports/{report_id}", headers=admin_headers)
    staff_list = client.get("/api/staff/reports?type=FOUND", headers=staff_headers)
    admin_list = client.get("/api/admin/reports?type=FOUND", headers=admin_headers)
    assert staff_detail.json()["ai_analysis"]["item_type"]["value"] == "Water bottle"
    assert admin_detail.json()["ai_analysis"]["distinctive_features"]["value"] == ["Silver cap"]
    assert staff_list.json()[0]["ai_analysis"]["analysis_status"] == "COMPLETED"
    assert admin_list.json()[0]["ai_analysis"]["analysis_status"] == "COMPLETED"


def test_legacy_report_database_migrates_claim_pending_status_without_losing_reports(tmp_path):
    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy-findly.db'}", connect_args={"check_same_thread": False})
    with legacy_engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, created_at DATETIME NOT NULL)"))
        connection.execute(text("CREATE TABLE reports (id INTEGER PRIMARY KEY, report_type VARCHAR(10) NOT NULL, item_name VARCHAR(120) NOT NULL, category VARCHAR(80), color VARCHAR(80), description TEXT, location VARCHAR(180) NOT NULL, item_date DATETIME, status VARCHAR(30) NOT NULL, user_id INTEGER, created_at DATETIME NOT NULL, FOREIGN KEY(user_id) REFERENCES users (id))"))
        connection.execute(text("INSERT INTO users (id, name, created_at) VALUES (1, 'Campus User', CURRENT_TIMESTAMP)"))
        connection.execute(text("INSERT INTO reports (id, report_type, item_name, location, status, user_id, created_at) VALUES (7, 'LOST', 'Blue notebook', 'Library', 'OPEN', 1, CURRENT_TIMESTAMP)"))

    from backend.app.database import initialize_database
    initialize_database(legacy_engine)
    with legacy_engine.begin() as connection:
        preserved = connection.execute(text("SELECT item_name, status FROM reports WHERE id = 7")).one()
        connection.execute(text("UPDATE reports SET status = 'CLAIM_PENDING' WHERE id = 7"))
        migrated = connection.execute(text("SELECT status FROM reports WHERE id = 7")).scalar_one()
    assert preserved == ("Blue notebook", "OPEN")
    assert migrated == "CLAIM_PENDING"
    legacy_engine.dispose()
