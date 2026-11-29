"""Handover scheduling, private notifications, analytics, and recognition checks."""

from datetime import date, time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.app.auth import hash_password
from backend.app.database import Base, get_db, initialize_database
from backend.app.models import OwnershipClaim, Report, User, UserNotification, UserRecognition


def test_database_initialization_enables_foreign_key_checks():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    try:
        initialize_database(engine)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_handover_notifications_metrics_and_badge(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "stage-eleven-test-secret-at-least-32-characters")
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
    try:
        with TestClient(main.app) as client:
            with sessions() as db:
                finder = User(name="Finder", email="finder-stage11@example.test", password_hash=hash_password("finder-password"), role="CAMPUS_USER", email_verified=True)
                claimant = User(name="Loster", email="loster-stage11@example.test", password_hash=hash_password("loster-password"), role="CAMPUS_USER", email_verified=True)
                staff = User(name="Office Staff", email="staff-stage11@example.test", password_hash=hash_password("staff-password"), role="STAFF", email_verified=True)
                admin = User(name="Findly Main Admin", email="yashonmars@gmail.com", password_hash=hash_password("admin-password"), role="MAIN_ADMIN", email_verified=True)
                db.add_all([finder, claimant, staff, admin])
                db.flush()
                report = Report(type="FOUND", item_name="Blue backpack", location="Library", status="CLAIMED", user_id=finder.id)
                db.add(report)
                db.flush()
                claim = OwnershipClaim(report_id=report.id, claimant_id=claimant.id, message="My backpack has a unique patch.", ownership_details="There is a green patch inside the front pocket.", status="APPROVED")
                db.add(claim)
                db.commit()
                report_id, claim_id = report.id, claim.id

            def login(email: str, password: str, account_type: str) -> dict:
                response = client.post("/api/auth/login", json={"email": email, "password": password, "account_type": account_type})
                assert response.status_code == 200, response.text
                return {"Authorization": f"Bearer {response.json()['access_token']}"}

            staff_headers = login("staff-stage11@example.test", "staff-password", "STAFF")
            admin_headers = login("yashonmars@gmail.com", "admin-password", "ADMIN")
            claimant_headers = login("loster-stage11@example.test", "loster-password", "CAMPUS_USER")
            finder_headers = login("finder-stage11@example.test", "finder-password", "CAMPUS_USER")

            schedule_response = client.post("/api/staff/handovers", headers=staff_headers, json={"claim_id": claim_id, "scheduled_date": "2099-06-20", "scheduled_time": "13:30", "location": "Lost & Found Office"})
            assert schedule_response.status_code == 201, schedule_response.text
            handover_id = schedule_response.json()["id"]
            assert schedule_response.json()["status"] == "SCHEDULED"
            claimant_notices = client.get("/api/notifications", headers=claimant_headers)
            assert claimant_notices.status_code == 200
            assert "2099-06-20" in claimant_notices.json()[0]["message"]
            notice_id = claimant_notices.json()[0]["id"]
            assert client.patch(f"/api/notifications/{notice_id}/read", headers=finder_headers).status_code == 404

            assert client.post(f"/api/staff/handovers/{handover_id}/confirm", headers=staff_headers, json={"recipient_identity_checked": False}).status_code == 422
            completed = client.post(f"/api/staff/handovers/{handover_id}/confirm", headers=staff_headers, json={"recipient_identity_checked": True})
            assert completed.status_code == 200, completed.text
            assert completed.json()["status"] == "HANDED_OVER"

            finder_notices = client.get("/api/notifications", headers=finder_headers)
            assert any(item["notification_type"] == "ITEM_RETURNED" for item in finder_notices.json())
            assert len(client.get("/api/recognition/me", headers=finder_headers).json()) == 1
            assert client.get("/api/analytics/staff", headers=staff_headers).json()["totals"]["returned_items"] == 1
            assert client.get("/api/analytics/admin", headers=staff_headers).status_code == 403
            admin_analytics = client.get("/api/analytics/admin", headers=admin_headers)
            assert admin_analytics.status_code == 200
            assert admin_analytics.json()["totals"]["admins"] == 1
            assert client.get("/api/analytics/staff", headers=claimant_headers).status_code == 403
            with sessions() as db:
                assert db.scalar(select(Report.status).where(Report.id == report_id)) == "RETURNED"
                assert db.scalar(select(UserRecognition.id).where(UserRecognition.badge_key == "HELPFUL_FINDER")) is not None
                assert db.scalar(select(UserNotification.id).where(UserNotification.notification_type == "ITEM_RETURNED")) is not None
    finally:
        main.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
