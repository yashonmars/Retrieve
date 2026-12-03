"""Profile preferences, safe live discovery, and owner report-edit checks."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import main
from backend.app.models import MatchReview, NotificationPreference, OwnershipClaim, Report, ReportAIAnalysis, User, UserNotification
from backend.app.rate_limit import SlidingWindowLimiter
from backend.app.services.notifications import notify_user
from backend.app.services import notifications as notification_service
from backend.app.routes import reports as report_routes
from backend.app.routes import ai as ai_routes
from backend.tests.test_auth import client, login, register


def test_campus_profile_and_password_change(client):
    register(client, "CAMPUS_USER", "profile@example.com")
    token = login(client, "profile@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/api/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "profile@example.com"
    assert "password_hash" not in profile.json()

    changed = client.patch("/api/profile", json={"name": "Updated Member", "campus_affiliation": "FACULTY"}, headers=headers)
    assert changed.status_code == 200
    assert changed.json()["role"] == "CAMPUS_USER"
    assert client.patch("/api/profile", json={"name": "Updated Member", "role": "STAFF"}, headers=headers).status_code == 422

    defaults = client.get("/api/profile/notifications", headers=headers)
    assert defaults.status_code == 200 and defaults.json()["email_claims"] is False
    saved = client.put("/api/profile/notifications", json={"in_app_matches": False, "in_app_claims": True, "in_app_handovers": True, "in_app_recovery": True, "email_matches": True, "email_claims": False, "email_handovers": False, "email_recovery": False}, headers=headers)
    assert saved.status_code == 200 and saved.json()["email_matches"] is True

    assert client.post("/api/profile/password", json={"current_password": "wrong-password", "new_password": "another-password-123"}, headers=headers).status_code == 400
    response = client.post("/api/profile/password", json={"current_password": "findly-password-123", "new_password": "another-password-123"}, headers=headers)
    assert response.status_code == 200
    refreshed_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get("/api/profile", headers=refreshed_headers).status_code == 200
    assert client.post("/api/auth/login", json={"email": "profile@example.com", "password": "another-password-123"}).status_code == 200


def test_owner_report_edit_and_claim_lock(client):
    register(client, "CAMPUS_USER", "edit-owner@example.com")
    register(client, "CAMPUS_USER", "edit-other@example.com")
    owner = login(client, "edit-owner@example.com")
    other = login(client, "edit-other@example.com")
    headers = {"Authorization": f"Bearer {owner}"}
    created = client.post("/api/reports/lost", json={"item_name": "Blue backpack", "location": "Library", "latitude": 28.45, "longitude": 77.58, "location_accuracy_m": 35, "location_source": "DEVICE"}, headers=headers)
    assert created.status_code == 201
    report_id = created.json()["id"]
    assert created.json()["can_edit"] is False  # Create response does not grant an edit affordance.
    assert client.get(f"/api/reports/{report_id}", headers=headers).json()["can_edit"] is True
    assert client.patch(f"/api/reports/{report_id}", json={"item_name": "Updated backpack"}, headers={"Authorization": f"Bearer {other}"}).status_code == 404
    edited = client.patch(f"/api/reports/{report_id}", json={"item_name": "Updated backpack", "description": "Blue tag on the side"}, headers=headers)
    assert edited.status_code == 200 and edited.json()["item_name"] == "Updated backpack"
    with Session(main.engine) as db:
        report = db.get(Report, report_id)
        assert report is not None and report.latitude == 28.45
        claimant = db.scalar(select(User).where(User.email == "edit-other@example.com"))
        assert claimant is not None
        db.add(OwnershipClaim(report_id=report_id, claimant_id=claimant.id, message="This is mine", ownership_details="A private identifying detail", status="REJECTED"))
        db.commit()
    locked = client.patch(f"/api/reports/{report_id}", json={"item_name": "Do not change"}, headers=headers)
    assert locked.status_code == 409


def test_authenticated_archive_does_not_return_private_report_fields(client):
    register(client, "CAMPUS_USER", "archive-owner@example.com")
    token = login(client, "archive-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/reports/lost", json={"item_name": "Silver laptop", "location": "Room 204 exact corner", "category": "Electronics", "brand": "Example", "description": "Private description", "latitude": 28.45, "longitude": 77.58, "location_source": "DEVICE", "campus_landmark": "Academic Block"}, headers=headers)
    assert created.status_code == 201
    archive = client.get("/api/archive/reports?type=LOST&category=Electronics&page=1&page_size=5", headers=headers)
    assert archive.status_code == 200
    item = archive.json()["items"][0]
    assert item["campus_area"] == "Academic Block"
    assert not {"user_id", "reporter_name", "image_url", "latitude", "longitude", "description", "brand", "location"} & item.keys()


def test_sensitive_endpoint_limiter_returns_429_after_limit():
    limiter = SlidingWindowLimiter()
    limiter.check("login:account", limit=2, window_seconds=60)
    limiter.check("login:account", limit=2, window_seconds=60)
    try:
        limiter.check("login:account", limit=2, window_seconds=60)
    except Exception as error:
        assert getattr(error, "status_code", None) == 429
    else:
        raise AssertionError("The limiter accepted a request after its configured limit.")


def test_found_report_edit_keeps_manual_fields_and_invalidates_old_vision(client):
    register(client, "CAMPUS_USER", "found-edit@example.test")
    headers = {"Authorization": f"Bearer {login(client, 'found-edit@example.test')}"}
    image_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
    created = client.post("/api/reports/found", data={"item_name": "Blue bottle", "location": "Library", "category": "Drinkware"}, files={"image": ("bottle.png", image_bytes, "image/png")}, headers=headers)
    assert created.status_code == 201
    report_id = created.json()["id"]
    with Session(main.engine) as db:
        row = db.get(Report, report_id)
        assert row is not None
        old_path = report_routes.resolve_found_image_path(row.image_url, report_routes.FOUND_UPLOAD_DIR)
        row.ai_analysis = ReportAIAnalysis(report_id=report_id, analysis_status="COMPLETED", provider="mock-test", overall_confidence=0.7, visible_text=[], distinctive_features=[], field_confidence={})
        db.commit()

    changed = client.patch(f"/api/reports/{report_id}/found", data={"item_name": "Blue steel bottle", "description": "A small dent"}, headers=headers)
    assert changed.status_code == 200, changed.text
    assert changed.json()["item_name"] == "Blue steel bottle"
    assert changed.json()["location"] == "Library"

    replacement = b"\x89PNG\r\n\x1a\n" + b"\x01" * 24
    changed_image = client.patch(f"/api/reports/{report_id}/found", data={"color": "Blue"}, files={"image": ("new.png", replacement, "image/png")}, headers=headers)
    assert changed_image.status_code == 200, changed_image.text
    assert changed_image.json()["ai_analysis"] is None
    assert old_path is not None and not old_path.exists()


def test_distance_signal_requires_both_reasonably_accurate_device_fixes():
    from backend.app.services.report_matching import _pair_signals, gps_distance_km

    lost = Report(type="LOST", item_name="Black keys", location="Library", latitude=28.45, longitude=77.58, location_accuracy_m=25, location_source="DEVICE")
    found = Report(type="FOUND", item_name="Black keys", location="Library", latitude=28.4502, longitude=77.5802, location_accuracy_m=30, location_source="DEVICE")
    signals, reasons = _pair_signals(lost, found)
    assert gps_distance_km(lost, found) is not None
    assert signals["gps_distance"] == 1
    assert "gps_distance" in reasons
    found.location_accuracy_m = 5000
    assert gps_distance_km(lost, found) is None


def test_preference_can_disable_in_app_match_alerts(client):
    register(client, "CAMPUS_USER", "notify-pref@example.test")
    token = login(client, "notify-pref@example.test")
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == "notify-pref@example.test"))
        assert user is not None
        db.add(NotificationPreference(user_id=user.id, in_app_matches=False))
        db.commit()
        notify_user(db, user.id, title="Possible match", message="Review it", notification_type="POSSIBLE_MATCH")
        db.commit()
        hidden = db.scalar(select(UserNotification).where(UserNotification.user_id == user.id))
        assert hidden is not None and hidden.is_hidden
    assert client.get("/api/notifications", headers={"Authorization": f"Bearer {token}"}).json() == []


def test_opted_in_email_notice_is_queued_once_and_contains_no_private_details(client, monkeypatch):
    register(client, "CAMPUS_USER", "notify-email@example.test")
    queued = []
    monkeypatch.setattr(notification_service._email_executor, "submit", lambda *args: queued.append(args))
    with Session(main.engine) as db:
        user = db.scalar(select(User).where(User.email == "notify-email@example.test"))
        assert user is not None
        db.add(NotificationPreference(user_id=user.id, email_matches=True))
        db.commit()
        notify_user(
            db,
            user.id,
            title="Match found",
            message="Possible match for a private lost report.",
            notification_type="POSSIBLE_MATCH",
        )
        db.commit()
        notify_user(
            db,
            user.id,
            title="Match found again",
            message="Possible match for a private lost report.",
            notification_type="POSSIBLE_MATCH",
        )
        db.commit()

    assert len(queued) == 1
    assert queued[0][0] is notification_service._deliver_generic_email
    assert queued[0][1:] == ("notify-email@example.test", "POSSIBLE_MATCH")


def test_safe_archive_detail_can_submit_a_claim_without_exposing_full_report(client):
    register(client, "CAMPUS_USER", "safe-found-owner@example.test")
    register(client, "CAMPUS_USER", "safe-claimant@example.test")
    owner_headers = {"Authorization": f"Bearer {login(client, 'safe-found-owner@example.test')}"}
    claimant_headers = {"Authorization": f"Bearer {login(client, 'safe-claimant@example.test')}"}
    found = client.post("/api/reports/found", data={"item_name": "Silver water bottle", "location": "exact locker area", "category": "Drinkware", "description": "Private detailed description", "campus_landmark": "Library"}, headers=owner_headers)
    assert found.status_code == 201
    report_id = found.json()["id"]
    safe = client.get(f"/api/archive/reports/{report_id}", headers=claimant_headers)
    assert safe.status_code == 200
    assert "description" not in safe.json() and "location" not in safe.json()
    claim = client.post("/api/claims", json={"report_id": report_id, "message": "I lost a silver bottle yesterday.", "ownership_details": "There is a small blue sticker under the cap."}, headers=claimant_headers)
    assert claim.status_code == 201


def test_staff_ai_status_reports_mock_model_availability_without_revealing_url(client, monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen2.5vl:3b"}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url):
            return Response()

    monkeypatch.setenv("VISION_API_URL", "http://private-model-host:11434/api/chat")
    monkeypatch.setenv("VISION_MODEL", "qwen2.5vl:3b")
    monkeypatch.setattr(ai_routes.httpx, "AsyncClient", Client)
    response = client.post("/api/auth/login", json={"email": "yashonmars@gmail.com", "password": "test-admin-password", "account_type": "ADMIN"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    status_response = client.get("/api/ai/status", headers=headers)
    assert status_response.status_code == 200
    assert status_response.json()["available"] is True
    assert status_response.json()["model_available"] is True
    assert "private-model-host" not in status_response.text


def test_match_refresh_removes_only_unreviewed_stale_suggestions(client):
    register(client, "CAMPUS_USER", "gps-match-loster@example.test")
    register(client, "CAMPUS_USER", "gps-match-finder@example.test")
    lost_headers = {"Authorization": f"Bearer {login(client, 'gps-match-loster@example.test')}"}
    found_headers = {"Authorization": f"Bearer {login(client, 'gps-match-finder@example.test')}"}
    lost = client.post("/api/reports/lost", json={"item_name": "Blue wallet", "category": "Accessories", "color": "Blue", "location": "Library"}, headers=lost_headers).json()
    found = client.post("/api/reports/found", data={"item_name": "Blue wallet", "category": "Accessories", "color": "Blue", "location": "Library"}, headers=found_headers).json()
    generated = client.post(f"/api/reports/{lost['id']}/generate-matches", headers=lost_headers)
    assert generated.status_code == 200 and generated.json()
    with Session(main.engine) as db:
        pair = db.scalar(select(MatchReview).where(MatchReview.lost_report_id == lost["id"], MatchReview.found_report_id == found["id"]))
        assert pair is not None
        pair.status = "CONFIRMED"
        db.commit()
    changed = client.patch(f"/api/reports/{lost['id']}", json={"item_name": "Chemistry textbook", "category": "Books", "color": None, "brand": None, "description": None}, headers=lost_headers)
    assert changed.status_code == 200
    with Session(main.engine) as db:
        pair = db.scalar(select(MatchReview).where(MatchReview.lost_report_id == lost["id"], MatchReview.found_report_id == found["id"]))
        assert pair is not None and pair.status == "CONFIRMED"


def test_invalid_gps_coordinate_pairs_are_rejected(client):
    register(client, "CAMPUS_USER", "coordinates@example.test")
    headers = {"Authorization": f"Bearer {login(client, 'coordinates@example.test')}"}
    partial = client.post("/api/reports/lost", json={"item_name": "Keys", "location": "Library", "latitude": 28.4}, headers=headers)
    out_of_range = client.post("/api/reports/lost", json={"item_name": "Keys", "location": "Library", "latitude": 128, "longitude": 77}, headers=headers)
    assert partial.status_code == 422
    assert out_of_range.status_code == 422


def test_duplicate_check_returns_safe_nonblocking_hint(client):
    register(client, "CAMPUS_USER", "duplicates@example.test")
    headers = {"Authorization": f"Bearer {login(client, 'duplicates@example.test')}"}
    created = client.post("/api/reports/lost", json={"item_name": "Black wireless headphones", "category": "Electronics", "location": "Library"}, headers=headers)
    assert created.status_code == 201
    response = client.get("/api/reports/duplicates/check?type=LOST&item_name=wireless%20headphones&category=Electronics", headers=headers)
    assert response.status_code == 200
    assert response.json()["matches"][0]["id"] == created.json()["id"]
    assert "location" not in response.json()["matches"][0]
