"""AI analysis endpoints, separate from report creation and staff routes."""

from typing import Annotated
from pathlib import Path
from urllib.parse import urlparse
import os

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_roles
from ..database import get_db
from ..image_storage import (
    FOUND_UPLOAD_DIR,
    MAX_IMAGE_BYTES,
    image_extension,
    resolve_found_image_path,
)
from ..models import Report, ReportAIAnalysis, User, current_time
from ..routes.reports import can_view_report, report_ai_analysis_response
from ..schemas_ai import FoundImageAnalysis, ReportAIAnalysisRead
from ..services.analysis_storage import store_report_analysis
from ..services.analysis_token import issue_analysis_token
from ..services.vision_ai import (
    VisionInvalidResponse,
    VisionProviderRateLimited,
    VisionProviderTimeout,
    VisionProviderUnavailable,
    analyze_found_image,
)
from ..rate_limit import limit_request

router = APIRouter(prefix="/api/ai", tags=["computer vision AI"])
report_router = APIRouter(prefix="/api/reports", tags=["report image analysis"])


@router.get("/status", summary="Check whether the optional vision model is ready")
async def vision_status(
    _: User = Depends(require_roles("STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN")),
) -> dict[str, object]:
    """Check Ollama reachability and model presence without revealing its URL."""
    api_url = os.getenv("VISION_API_URL", "http://localhost:11434/api/chat")
    model_name = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
    parsed = urlparse(api_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return {
            "available": False,
            "model_available": False,
            "message": "Vision service configuration is invalid.",
        }
    tags_url = f"{parsed.scheme}://{parsed.netloc}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(tags_url)
            response.raise_for_status()
            models = response.json().get("models", [])
        available = any(
            isinstance(model, dict)
            and model.get("name", "").split(":")[0] == model_name.split(":")[0]
            for model in models
        )
        return {
            "available": True,
            "model_available": available,
            "message": (
                "Vision model is ready."
                if available
                else "Ollama is running, but the configured model is not installed."
            ),
        }
    except (httpx.HTTPError, ValueError, AttributeError):
        return {
            "available": False,
            "model_available": False,
            "message": "Vision analysis is unavailable. Manual report entry remains available.",
        }


@router.post(
    "/analyze-found-item",
    response_model=FoundImageAnalysis,
    summary="Suggest found-item details from a photo",
    description=(
        "Campus User endpoint. It analyzes a JPEG, PNG, or WebP image up to 5 MB "
        "using the configured "
        "local Ollama vision model. This endpoint does not save the image or submit a report."
    ),
)
async def analyze_found_item(
    image: Annotated[UploadFile, File(description="JPEG, PNG, or WebP image; maximum 5 MB")],
    request: Request,
    user: User = Depends(require_roles("CAMPUS_USER")),
) -> FoundImageAnalysis:
    """Validate a photo and return suggestions without saving or submitting it."""
    limit_request(
        request,
        "vision-analysis",
        str(user.id),
        limit=20,
        window_seconds=3600,
    )
    contents = await image.read(MAX_IMAGE_BYTES + 1)
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be no larger than 5 MB.")
    if image_extension(image.content_type, contents) is None:
        raise HTTPException(status_code=415, detail="Choose a valid JPEG, PNG, or WebP image.")

    try:
        result = await analyze_found_image(contents, image.content_type or "")
        token = issue_analysis_token(user.id, contents, result)
        return result.model_copy(update={"analysis_token": token})
    except VisionProviderTimeout as error:
        raise HTTPException(
            status_code=504,
            detail="Image analysis timed out. You can continue by filling in the report yourself.",
        ) from error
    except VisionProviderRateLimited as error:
        raise HTTPException(
            status_code=429,
            detail="Image analysis is busy. You can continue by filling in the report yourself.",
        ) from error
    except VisionProviderUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Image analysis is unavailable. "
                "You can continue by filling in the report yourself."
            ),
        ) from error
    except VisionInvalidResponse as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "The AI could not return usable suggestions. "
                "You can continue by filling in the report yourself."
            ),
        ) from error


def _set_failed(analysis: ReportAIAnalysis, db: Session) -> None:
    analysis.analysis_status = "FAILED"
    analysis.updated_at = current_time()
    db.commit()


def _load_report_image(
    report_id: int,
    user: User,
    db: Session,
) -> tuple[Report, bytes, str]:
    """Check access and load a supported image from a Found report."""
    report = db.get(Report, report_id)
    if report is None or not can_view_report(report, user, db):
        raise HTTPException(status_code=404, detail="Report not found.")
    if user.role == "CAMPUS_USER" and report.user_id != user.id:
        raise HTTPException(status_code=404, detail="Report not found.")
    if report.type != "FOUND":
        raise HTTPException(status_code=422, detail="Only Found reports can be analyzed.")

    image_path = resolve_found_image_path(report.image_url, FOUND_UPLOAD_DIR)
    if image_path is None:
        raise HTTPException(
            status_code=422,
            detail="This Found report has no stored photo to analyze.",
        )

    try:
        if image_path.stat().st_size > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be no larger than 5 MB.")
        contents = image_path.read_bytes()
    except OSError:
        raise HTTPException(status_code=404, detail="Report photo not found.") from None

    content_type_by_suffix = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    content_type = content_type_by_suffix.get(Path(image_path.name).suffix.lower())
    if image_extension(content_type, contents) is None:
        raise HTTPException(status_code=415, detail="The stored photo is not a supported image.")
    return report, contents, content_type or ""


def _mark_analysis_processing(report: Report, db: Session) -> ReportAIAnalysis:
    """Reset the saved suggestions and mark a new analysis as in progress."""
    saved = db.query(ReportAIAnalysis).filter(
        ReportAIAnalysis.report_id == report.id
    ).one_or_none()
    if saved is None:
        saved = ReportAIAnalysis(report_id=report.id, provider="ollama")
        db.add(saved)

    saved.item_type = None
    saved.category = None
    saved.color = None
    saved.brand = None
    saved.model = None
    saved.visible_text = []
    saved.visual_description = None
    saved.distinctive_features = []
    saved.field_confidence = {}
    saved.overall_confidence = 0
    saved.provider = "ollama"
    saved.analysis_status = "PROCESSING"
    saved.updated_at = current_time()
    db.commit()
    db.refresh(saved)
    return saved


def _vision_analysis_http_error(error: Exception) -> HTTPException:
    """Translate a known vision provider failure into a safe API response."""
    responses = (
        (
            VisionProviderRateLimited,
            429,
            "Image analysis is busy. You can retry later or enter details manually.",
        ),
        (
            VisionProviderTimeout,
            504,
            "Image analysis timed out. You can retry or enter details manually.",
        ),
        (
            VisionProviderUnavailable,
            503,
            "AI analysis is temporarily unavailable. You can retry or enter details manually.",
        ),
        (
            VisionInvalidResponse,
            502,
            "The AI response could not be used. You can retry or enter details manually.",
        ),
    )
    for error_type, status_code, detail in responses:
        if isinstance(error, error_type):
            return HTTPException(status_code=status_code, detail=detail)
    return HTTPException(
        status_code=502,
        detail="Image analysis failed. You can retry or enter details manually.",
    )


@report_router.post(
    "/{report_id}/analyze-image",
    response_model=ReportAIAnalysisRead,
    summary="Analyze and save visual suggestions for a Found report",
    description=(
        "Analyzes the stored photo of a Found report with the configured local Ollama "
        "vision model. The latest result is saved on that report. This does not "
        "determine ownership or report status."
    ),
)
async def analyze_report_image(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportAIAnalysisRead:
    """Analyze the report's stored photo after checking the existing report access rules."""
    report, contents, content_type = _load_report_image(report_id, user, db)
    saved = _mark_analysis_processing(report, db)

    try:
        result = await analyze_found_image(contents, content_type)
    except (
        VisionProviderRateLimited,
        VisionProviderTimeout,
        VisionProviderUnavailable,
        VisionInvalidResponse,
    ) as error:
        _set_failed(saved, db)
        raise _vision_analysis_http_error(error) from None
    except Exception as error:
        _set_failed(saved, db)
        raise _vision_analysis_http_error(error) from None

    saved = store_report_analysis(db, report.id, result)
    db.commit()
    db.refresh(saved)
    return report_ai_analysis_response(saved)
