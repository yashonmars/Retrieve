"""Computer-vision API contract tests with a mocked local vision model."""

import asyncio
import json as json_module

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.app.database import Base, get_db
from backend.app.routes import ai as ai_routes
from backend.app.routes import reports as report_routes
from backend.app.schemas_ai import FieldConfidence, VisionModelOutput
from backend.app.services import vision_ai
from backend.tests.helpers import register_and_verify

PNG_HEADER = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
CONFIDENT = {
    "item": 0.92,
    "category": 0.9,
    "color": 0.9,
    "brand": 0.9,
    "visible_text": 0.9,
    "characteristics": 0.9,
    "description": 0.9,
}


@pytest.fixture
def client(monkeypatch, tmp_path, verification_mailbox):
    monkeypatch.setenv("JWT_SECRET_KEY", "vision-test-secret-that-is-at-least-32-characters")
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = test_sessions()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "engine", test_engine)
    upload_dir = tmp_path / "found_items"
    monkeypatch.setattr(report_routes, "FOUND_UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(ai_routes, "FOUND_UPLOAD_DIR", upload_dir)
    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        test_client._verification_mailbox = verification_mailbox
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture
def finder_headers(client: TestClient) -> dict[str, str]:
    register_and_verify(client, {"name": "Vision Finder", "email": "vision-finder@example.com", "password": "findly-test-password", "role": "CAMPUS_USER"})
    login = client.post(
        "/api/auth/login",
        json={"email": "vision-finder@example.com", "password": "findly-test-password"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def vision_result(
    *,
    item: str = "Unknown",
    category: str = "Unknown",
    color: str = "Unknown",
    brand: str = "Unknown",
    visible_text: str = "Not detected",
    characteristics: str = "Unknown",
    description: str = "Unknown",
    model: str = "Unknown",
    distinctive_features: list[str] | None = None,
    scores: dict[str, float] | None = None,
) -> VisionModelOutput:
    return VisionModelOutput(
        item=item,
        category=category,
        color=color,
        brand=brand,
        visible_text=visible_text,
        characteristics=characteristics,
        description=description,
        confidence=FieldConfidence(**(scores or {key: 0.0 for key in CONFIDENT})),
        model=model,
        distinctive_features=distinctive_features or [],
    )


def post_image(client: TestClient, headers: dict[str, str] | None = None, image: bytes = PNG_HEADER, content_type: str = "image/png"):
    return client.post(
        "/api/ai/analyze-found-item",
        files={"image": ("sample.png", image, content_type)},
        headers=headers or {},
    )


def post_found_report(client: TestClient, headers: dict[str, str], *, image: bytes | None = PNG_HEADER):
    files = {"image": ("found.png", image, "image/png")} if image is not None else None
    return client.post(
        "/api/reports/found",
        data={"item_name": "Blue bottle", "location": "Library"},
        files=files,
        headers=headers,
    )


@pytest.mark.parametrize(
    ("case_name", "model_result", "expected_item", "expected_category"),
    [
        (
            "clear electronics",
            vision_result(item="Wireless earbuds", category="Electronics", color="Black", scores=CONFIDENT),
            "Wireless earbuds",
            "Electronics",
        ),
        (
            "clothing",
            vision_result(item="Hoodie", category="Clothing", color="Blue", scores=CONFIDENT),
            "Hoodie",
            "Clothing",
        ),
        (
            "water bottle",
            vision_result(item="Water bottle", category="Drinkware", color="Green", scores=CONFIDENT),
            "Water bottle",
            "Drinkware",
        ),
        (
            "book",
            vision_result(item="Paperback book", category="Books", color="Red", scores=CONFIDENT),
            "Paperback book",
            "Books",
        ),
        (
            "visible brand",
            vision_result(item="Earbuds", category="Electronics", brand="JBL", visible_text="JBL", scores=CONFIDENT),
            "Earbuds",
            "Electronics",
        ),
        (
            "no readable text",
            vision_result(item="Mug", category="Drinkware", visible_text="Not detected", scores=CONFIDENT),
            "Mug",
            "Drinkware",
        ),
    ],
)
def test_ai_endpoint_returns_reviewable_suggestions_for_example_cases(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
    case_name: str,
    model_result: VisionModelOutput,
    expected_item: str,
    expected_category: str,
):
    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return model_result

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    response = post_image(client, finder_headers)

    assert response.status_code == 200, case_name
    result = response.json()
    assert result["item"] == expected_item
    assert result["category"] == expected_category
    assert result["confidence"]["item"] > 0
    assert result["status"] == "analyzed"
    assert "please review before submitting" in result["message"].lower()


def test_blurry_low_confidence_image_returns_unknown_values(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    low_scores = {key: 0.2 for key in CONFIDENT}

    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return vision_result(item="Maybe a phone", category="Electronics", scores=low_scores)

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    result = post_image(client, finder_headers).json()

    assert result["status"] == "no_detection"
    assert result["item"] == "Unknown"
    assert result["confidence"]["item"] == 0


def test_partial_low_confidence_suggestions_are_returned_but_labeled(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    partial_scores = {key: 0.5 for key in CONFIDENT}

    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return vision_result(item="Possibly a phone", category="Electronics", scores=partial_scores)

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    result = post_image(client, finder_headers).json()

    assert result["status"] == "low_confidence"
    assert result["item"] == "Possibly a phone"
    assert result["confidence"]["item"] == 0.5


def test_model_marks_unreadable_or_missing_information_as_not_detected(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return vision_result(item="Notebook", scores={**CONFIDENT, "visible_text": 0.0})

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    result = post_image(client, finder_headers).json()

    assert result["visible_text"] == "Not detected"
    assert result["confidence"]["visible_text"] == 0


def test_model_unavailable_timeout_and_invalid_response_keep_manual_flow(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    async def unavailable(_contents: bytes, _content_type: str):
        raise vision_ai.VisionProviderUnavailable

    monkeypatch.setattr(vision_ai, "request_vision_model", unavailable)
    unavailable_response = post_image(client, finder_headers)
    assert unavailable_response.status_code == 503
    assert "filling in the report yourself" in unavailable_response.json()["detail"]

    async def timeout(_contents: bytes, _content_type: str):
        raise vision_ai.VisionProviderTimeout

    monkeypatch.setattr(vision_ai, "request_vision_model", timeout)
    timeout_response = post_image(client, finder_headers)
    assert timeout_response.status_code == 504
    assert "filling in the report yourself" in timeout_response.json()["detail"]

    async def invalid(_contents: bytes, _content_type: str):
        raise vision_ai.VisionInvalidResponse

    monkeypatch.setattr(vision_ai, "request_vision_model", invalid)
    assert post_image(client, finder_headers).status_code == 502


def test_ai_route_requires_campus_user_and_checks_image_type_and_size(client: TestClient):
    assert post_image(client).status_code == 401

    register_and_verify(client, {"name": "AI Loster", "email": "ai-loster@example.com", "password": "findly-test-password", "role": "CAMPUS_USER"})
    token = client.post(
        "/api/auth/login",
        json={"email": "ai-loster@example.com", "password": "findly-test-password"},
    ).json()["access_token"]
    assert post_image(client, {"Authorization": f"Bearer {token}"}).status_code in {200, 502, 503, 504}

    register_and_verify(client, {"name": "AI Finder", "email": "ai-finder@example.com", "password": "findly-test-password", "role": "CAMPUS_USER"})
    finder_token = client.post(
        "/api/auth/login",
        json={"email": "ai-finder@example.com", "password": "findly-test-password"},
    ).json()["access_token"]
    finder_headers = {"Authorization": f"Bearer {finder_token}"}
    unsupported = post_image(client, finder_headers, content_type="application/pdf", image=b"%PDF-1.7")
    assert unsupported.status_code == 415
    too_large = PNG_HEADER + b"x" * (5 * 1024 * 1024)
    assert post_image(client, finder_headers, image=too_large).status_code == 413


def test_vision_model_request_uses_base64_image_and_json_schema(monkeypatch):
    captured: dict = {}
    model_output = vision_result(item="Textbook", scores=CONFIDENT)

    class FakeAsyncClient:
        def __init__(self, timeout: float):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url: str, json: dict):
            captured["url"] = url
            captured["request"] = json
            return httpx.Response(
                200,
                json={"message": {"content": model_output.model_dump_json()}},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(vision_ai.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setenv("VISION_API_URL", "http://vision.local/api/chat")
    output = asyncio.run(vision_ai.request_vision_model(PNG_HEADER, "image/png"))

    assert output.item == "Textbook"
    assert captured["url"] == "http://vision.local/api/chat"
    image_data = captured["request"]["messages"][1]["images"][0]
    assert image_data
    assert captured["request"]["format"] == VisionModelOutput.model_json_schema()


def test_vision_model_rejects_response_with_missing_attributes(monkeypatch):
    class FakeAsyncClient:
        def __init__(self, timeout: float):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url: str, json: dict):
            incomplete = vision_result(scores=CONFIDENT).model_dump()
            incomplete.pop("item")
            return httpx.Response(
                200,
                json={"message": {"content": json_module.dumps(incomplete)}},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(vision_ai.httpx, "AsyncClient", FakeAsyncClient)

    with pytest.raises(vision_ai.VisionInvalidResponse):
        asyncio.run(vision_ai.request_vision_model(PNG_HEADER, "image/png"))


def test_saved_report_analysis_returns_structured_values_and_reuses_one_record(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    confidence = {**CONFIDENT, "model": 0.72, "distinctive_features": 0.9}

    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return vision_result(
            item="Smartphone",
            category="Electronics",
            color="Black",
            brand="Apple",
            visible_text="Apple",
            description="Black smartphone with two rear cameras.",
            model="Unknown",
            distinctive_features=["Two rear camera lenses"],
            scores=confidence,
        )

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    created = post_found_report(client, finder_headers)
    assert created.status_code == 201
    report_id = created.json()["id"]

    first = client.post(f"/api/reports/{report_id}/analyze-image", headers=finder_headers)
    second = client.post(f"/api/reports/{report_id}/analyze-image", headers=finder_headers)

    assert first.status_code == 200
    result = first.json()
    assert result["analysis_status"] == "COMPLETED"
    assert result["item_type"] == {"value": "Smartphone", "confidence": 0.92}
    assert result["brand"]["value"] == "Apple"
    assert result["model"] == {"value": None, "confidence": 0}
    assert result["visible_text"]["value"] == ["Apple"]
    assert result["distinctive_features"]["value"] == ["Two rear camera lenses"]
    assert result["provider"] == "ollama"
    assert second.status_code == 200
    assert second.json()["id"] == result["id"]
    assert second.json()["updated_at"] >= result["updated_at"]

    report = client.get(f"/api/reports/{report_id}", headers=finder_headers).json()
    assert report["ai_analysis"]["id"] == result["id"]
    assert report["item_name"] == "Blue bottle"  # AI does not overwrite manual report fields.


def test_reviewed_report_keeps_ai_suggestions_separate_and_binds_them_to_image(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
):
    async def fake_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        return vision_result(
            item="Black smartphone",
            category="Electronics",
            brand="Unknown",
            model="Unknown",
            scores=CONFIDENT,
        )

    monkeypatch.setattr(vision_ai, "request_vision_model", fake_model)
    analysis = post_image(client, finder_headers)
    assert analysis.status_code == 200
    token = analysis.json()["analysis_token"]
    assert token

    submitted = client.post(
        "/api/reports/found",
        data={
            "item_name": "Phone, confirmed by me",
            "location": "Lecture hall",
            "category": "Electronics, updated",
            "ai_analysis_token": token,
        },
        files={"image": ("found.png", PNG_HEADER, "image/png")},
        headers=finder_headers,
    )
    assert submitted.status_code == 201
    report = submitted.json()
    assert report["item_name"] == "Phone, confirmed by me"
    assert report["category"] == "Electronics, updated"
    assert report["ai_analysis"]["item_type"]["value"] == "Black smartphone"
    assert report["ai_analysis"]["category"]["value"] == "Electronics"

    mismatched = client.post(
        "/api/reports/found",
        data={"item_name": "Manual item", "location": "Library", "ai_analysis_token": token},
        files={"image": ("other.png", PNG_HEADER + b"different", "image/png")},
        headers=finder_headers,
    )
    assert mismatched.status_code == 201
    assert mismatched.json()["ai_analysis"] is None
    assert mismatched.json()["item_name"] == "Manual item"


def test_saved_report_analysis_checks_auth_report_type_image_and_ownership(
    client: TestClient,
    finder_headers: dict[str, str],
):
    with_image = post_found_report(client, finder_headers).json()
    without_image = post_found_report(client, finder_headers, image=None).json()
    lost = client.post(
        "/api/reports/lost",
        json={"item_name": "Lost glasses", "location": "Classroom"},
        headers=finder_headers,
    ).json()

    assert client.post(f"/api/reports/{with_image['id']}/analyze-image").status_code == 401
    assert client.post("/api/reports/99999/analyze-image", headers=finder_headers).status_code == 404
    assert client.post(f"/api/reports/{lost['id']}/analyze-image", headers=finder_headers).status_code == 422
    assert client.post(f"/api/reports/{without_image['id']}/analyze-image", headers=finder_headers).status_code == 422

    register_and_verify(client, {"name": "Other finder", "email": "other-ai-finder@example.com", "password": "findly-test-password"})
    other_token = client.post(
        "/api/auth/login",
        json={"email": "other-ai-finder@example.com", "password": "findly-test-password"},
    ).json()["access_token"]
    assert client.post(
        f"/api/reports/{with_image['id']}/analyze-image",
        headers={"Authorization": f"Bearer {other_token}"},
    ).status_code == 404


@pytest.mark.parametrize(
    ("provider_error", "expected_status"),
    [
        (vision_ai.VisionProviderUnavailable, 503),
        (vision_ai.VisionProviderTimeout, 504),
        (vision_ai.VisionInvalidResponse, 502),
        (vision_ai.VisionProviderRateLimited, 429),
    ],
)
def test_saved_report_analysis_failure_is_safe_and_manual_report_remains(
    client: TestClient,
    finder_headers: dict[str, str],
    monkeypatch,
    provider_error: type[Exception],
    expected_status: int,
):
    async def failed_model(_contents: bytes, _content_type: str) -> VisionModelOutput:
        raise provider_error()

    monkeypatch.setattr(vision_ai, "request_vision_model", failed_model)
    report = post_found_report(client, finder_headers).json()
    response = client.post(f"/api/reports/{report['id']}/analyze-image", headers=finder_headers)

    assert response.status_code == expected_status
    assert "manually" in response.json()["detail"] or "retry" in response.json()["detail"]
    saved_report = client.get(f"/api/reports/{report['id']}", headers=finder_headers)
    assert saved_report.status_code == 200
    assert saved_report.json()["ai_analysis"]["analysis_status"] == "FAILED"
    assert saved_report.json()["item_name"] == "Blue bottle"
