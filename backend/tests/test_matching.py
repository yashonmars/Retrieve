"""Stage 9 match scoring and API tests. Matching does not call the vision provider."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.app.auth import hash_password
from backend.app.database import Base, get_db, initialize_database
from backend.app.models import MatchReview, Report, ReportAIAnalysis, User
from backend.app.services.report_matching import date_similarity, text_similarity
from backend.tests.helpers import register_and_verify


@pytest.fixture
def client(monkeypatch, verification_mailbox):
    monkeypatch.setenv("JWT_SECRET_KEY", "matching-test-secret-that-is-at-least-32-characters")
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
        test_client._test_sessions = sessions
        with sessions() as db:
            db.add(User(name="Main Admin", email="yashonmars@gmail.com", password_hash=hash_password("owner-test-password"), role="MAIN_ADMIN"))
            db.commit()
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def account(client: TestClient, email: str, role: str = "CAMPUS_USER") -> dict:
    if role == "STAFF":
        admin = client.post("/api/auth/login", json={"email": "yashonmars@gmail.com", "password": "owner-test-password", "account_type": "ADMIN"}).json()
        created = client.post("/api/admin/staff", json={"name": "Office Staff", "email": email, "password": "staff-test-password"}, headers={"Authorization": f"Bearer {admin['access_token']}"})
        assert created.status_code == 201
        password, portal = "staff-test-password", "STAFF"
    else:
        register_and_verify(client, {"name": email.split("@")[0], "email": email, "password": "campus-test-password", "role": role})
        password, portal = "campus-test-password", "CAMPUS_USER"
    response = client.post("/api/auth/login", json={"email": email, "password": password, "account_type": portal})
    assert response.status_code == 200
    return response.json()


def create_lost(client: TestClient, token: str, **values) -> dict:
    fields = {
        "item_name": "Black backpack",
        "category": "Bags",
        "brand": "Nike",
        "color": "Black",
        "description": "Black Nike backpack with laptop compartment and small red keychain.",
        "location": "Bennett Central Library",
        "date_time": "2026-10-02T15:00:00+05:30",
    }
    fields.update(values)
    response = client.post("/api/reports/lost", json=fields, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201, response.text
    return response.json()


def create_found(client: TestClient, token: str, **values) -> dict:
    fields = {
        "item_name": "Backpack",
        "category": "Bags",
        "brand": "Nike",
        "color": "Black",
        "description": "Black Nike bag with laptop section and red keychain attached.",
        "location": "Library 2nd Floor",
        "date_time": "2026-10-02T16:00:00+05:30",
    }
    fields.update(values)
    response = client.post("/api/reports/found", data=fields, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201, response.text
    return response.json()


def bearer(account_data: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {account_data['access_token']}"}


def test_text_and_date_similarity_are_supporting_signals():
    assert text_similarity("Central Library", "Library - Central") > 0.6
    assert text_similarity("MacBook laptop", "Apple laptop") > 0.2
    assert date_similarity(datetime(2026, 10, 2, tzinfo=timezone.utc), datetime(2026, 10, 3, tzinfo=timezone.utc)) == 1
    assert date_similarity(datetime(2026, 10, 2, tzinfo=timezone.utc), datetime(2026, 11, 2, tzinfo=timezone.utc)) == 0


def test_matching_endpoint_scores_reports_explains_reasons_and_reuses_pair(client: TestClient):
    loster = account(client, "match-loster@example.test")
    finder = account(client, "match-finder@example.test")
    lost = create_lost(client, loster["access_token"])
    found = create_found(client, finder["access_token"])
    lower_match = create_found(
        client,
        finder["access_token"],
        item_name="Black backpack",
        category="Bags",
        brand="Adidas",
        description="A black backpack.",
        location="Sports Complex",
        date_time="2026-09-01T12:00:00+05:30",
    )
    headers = bearer(loster)

    assert client.post(f"/api/reports/{lost['id']}/generate-matches").status_code == 401
    first = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=headers)
    second = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=headers)

    assert first.status_code == 200
    assert len(first.json()) == 2
    assert first.json()[0]["match_score"] >= first.json()[1]["match_score"]
    match = first.json()[0]
    assert match["found_report_id"] == found["id"]
    assert match["match_score"] >= 75
    assert match["match_level"] in {"STRONG", "VERY_STRONG"}
    assert match["status"] == "SUGGESTED"
    assert {"Same or similar category: Bags", "Same or similar brand: Nike", "Same or similar color: Black"}.issubset(set(match["reasons"]))
    assert "description" in " ".join(match["reasons"]).lower()
    assert "location" in " ".join(match["reasons"]).lower()
    assert "date" in " ".join(match["reasons"]).lower()
    assert "user_id" not in match["found_report"]
    assert "email" not in str(match["found_report"])
    assert second.json()[0]["match_score"] == match["match_score"]
    assert any(row["found_report_id"] == lower_match["id"] for row in first.json())

    with client._test_sessions() as db:
        assert db.scalar(select(func.count(MatchReview.id)).where(
            MatchReview.lost_report_id == lost["id"], MatchReview.found_report_id == found["id"]
        )) == 1


def test_no_candidates_mismatch_and_inactive_reports(client: TestClient):
    loster = account(client, "empty-match-loster@example.test")
    finder = account(client, "empty-match-finder@example.test")
    lost = create_lost(client, loster["access_token"], item_name="Silver eyeglasses", category="Accessories", brand=None, color="Silver", description="Thin metal frames", location="Auditorium")
    found = create_found(client, finder["access_token"], item_name="Red notebook", category="Books", brand=None, color="Red", description="Large ruled book", location="Sports complex")

    response = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster))
    assert response.status_code == 200
    assert response.json() == []
    other_user = account(client, "unrelated-match-user@example.test")
    assert client.get(f"/api/reports/{found['id']}", headers=bearer(other_user)).status_code == 404
    assert client.post("/api/reports/99999/generate-matches", headers=bearer(loster)).status_code == 404


def test_matching_only_by_color_does_not_make_a_candidate(client: TestClient):
    loster = account(client, "color-only-loster@example.test")
    finder = account(client, "color-only-finder@example.test")
    lost = create_lost(client, loster["access_token"], item_name="Red phone", category="Electronics", brand=None, color="Red", description=None, location="Library", date_time=None)
    create_found(client, finder["access_token"], item_name="Red scarf", category="Clothing", brand=None, color="Red", description=None, location="Sports Complex", date_time="")
    result = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster))
    assert result.status_code == 200
    assert result.json() == []


def test_saved_ai_visual_attributes_help_score_a_synonym_pair(client: TestClient):
    loster = account(client, "ai-match-loster@example.test")
    finder = account(client, "ai-match-finder@example.test")
    lost = create_lost(client, loster["access_token"], item_name="Apple laptop", category="Electronics", brand="Apple", model="MacBook Air", color="Silver", description="Laptop with a small star sticker", location="Engineering Building")
    found = create_found(client, finder["access_token"], item_name="MacBook", category=None, brand=None, model=None, color=None, description=None, location="Engineering")
    db = client._test_sessions()
    try:
        found_row = db.get(Report, found["id"])
        found_row.ai_analysis = ReportAIAnalysis(
            report_id=found["id"], item_type="laptop", category="Electronics", color="Silver",
            brand="Apple", model="MacBook Air", visual_description="Apple MacBook laptop with a star sticker",
            distinctive_features=["star sticker"], visible_text=["Apple"],
            field_confidence={"item_type": 0.95, "category": 0.92, "color": 0.94, "brand": 0.90, "model": 0.86, "visual_description": 0.9},
            overall_confidence=0.9, analysis_status="COMPLETED", provider="mock-test",
        )
        db.commit()
    finally:
        db.close()

    result = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster))
    assert result.status_code == 200
    assert result.json()[0]["found_report_id"] == found["id"]
    assert result.json()[0]["match_score"] >= 75
    assert "brand" in " ".join(result.json()[0]["reasons"]).lower()


def test_match_suggestions_visible_to_report_owners_staff_and_admin_without_ownership_decision(client: TestClient):
    loster = account(client, "pair-visible-loster@example.test")
    finder = account(client, "pair-visible-finder@example.test")
    staff = account(client, "pair-visible-staff@example.test", "STAFF")
    lost = create_lost(client, loster["access_token"])
    found = create_found(client, finder["access_token"])
    generated = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster))
    assert generated.status_code == 200

    assert client.get(f"/api/reports/{found['id']}/matches", headers=bearer(finder)).status_code == 200
    lost_detail = client.get(f"/api/reports/{lost['id']}", headers=bearer(finder))
    assert lost_detail.status_code == 200
    assert lost_detail.json()["reporter_name"] is None
    assert lost_detail.json()["user_id"] is None

    staff_matches = client.get("/api/staff/matches", headers=bearer(staff))
    assert staff_matches.status_code == 200
    item = staff_matches.json()[0]
    assert item["match_score"] >= 75
    reviewed = client.patch(
        f"/api/staff/matches/{lost['id']}/{found['id']}",
        json={"status": "REVIEWED"}, headers=bearer(staff),
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "REVIEWED"
    assert client.get(f"/api/reports/{lost['id']}", headers=bearer(loster)).json()["status"] == "OPEN"

    admin = client.post("/api/auth/login", json={"email": "yashonmars@gmail.com", "password": "owner-test-password", "account_type": "ADMIN"}).json()
    admin_matches = client.get("/api/admin/matches", headers=bearer(admin))
    assert admin_matches.status_code == 200
    assert admin_matches.json()[0]["status"] == "REVIEWED"
    assert client.get("/api/admin/matches").status_code == 403


def test_dismissed_candidate_hidden_from_users_and_closed_pair_not_returned(client: TestClient):
    loster = account(client, "dismiss-match-loster@example.test")
    finder = account(client, "dismiss-match-finder@example.test")
    staff = account(client, "dismiss-match-staff@example.test", "STAFF")
    lost = create_lost(client, loster["access_token"])
    found = create_found(client, finder["access_token"])
    assert client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster)).status_code == 200

    dismissed = client.patch(f"/api/staff/matches/{lost['id']}/{found['id']}", json={"status": "DISMISSED"}, headers=bearer(staff))
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "DISMISSED"
    assert client.get(f"/api/reports/{lost['id']}/matches", headers=bearer(loster)).json() == []
    closed = client.patch(f"/api/staff/reports/{found['id']}/status", json={"status": "CLOSED"}, headers=bearer(staff))
    assert closed.status_code == 200
    assert client.post(f"/api/reports/{lost['id']}/generate-matches", headers=bearer(loster)).json() == []


def test_existing_match_review_rows_survive_additive_schema_migration():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE match_reviews ("
            "id INTEGER PRIMARY KEY, lost_report_id INTEGER NOT NULL, found_report_id INTEGER NOT NULL, "
            "status VARCHAR(20) NOT NULL, reviewed_by_id INTEGER, updated_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO match_reviews (id, lost_report_id, found_report_id, status, updated_at) "
            "VALUES (7, 12, 23, 'CONFIRMED', '2026-10-01 10:00:00')"
        ))

    initialize_database(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("match_reviews")}
    assert {"match_score", "match_level", "reasons", "matching_method", "created_at"}.issubset(columns)
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT id, lost_report_id, found_report_id, status, created_at FROM match_reviews WHERE id = 7"
        )).one()
    assert row[:4] == (7, 12, 23, "CONFIRMED")
    assert row.created_at is not None
    engine.dispose()

