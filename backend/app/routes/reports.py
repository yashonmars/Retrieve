"""Report creation, owner details, and Staff report-management routes."""

from datetime import datetime
from typing import Annotated, Any, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_roles
from ..database import get_db
from ..image_storage import FOUND_UPLOAD_DIR, MAX_IMAGE_BYTES, image_extension, resolve_found_image_path
from ..models import MatchReview, Report, ReportAIAnalysis, User
from ..schemas import ReportCreate, ReportRead, ReportStatus, ReportStatusUpdate, ReportType
from ..schemas_ai import AITextField, AITextListField, FoundImageAnalysis, ReportAIAnalysisRead
from ..services.analysis_storage import store_report_analysis
from ..services.analysis_token import InvalidAnalysisToken, read_analysis_token
from ..services.audit import record_activity
from ..services.notifications import notify_user
from ..services.report_status import validate_report_status_change


router = APIRouter(tags=["reports"])
REPORT_VIEWER_ROLES = ("STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN")


def can_view_report(report: Report, user: User, db: Session | None = None) -> bool:
    """Allow owners and Office roles, plus a campus user's saved match candidate."""
    if user.role in REPORT_VIEWER_ROLES or report.user_id == user.id:
        return True
    if user.role != "CAMPUS_USER" or db is None or report.status in ("RETURNED", "CLOSED"):
        return False

    if report.type == "FOUND":
        statement = (
            select(MatchReview.id)
            .join(Report, Report.id == MatchReview.lost_report_id)
            .where(
                MatchReview.found_report_id == report.id,
                MatchReview.status != "DISMISSED",
                Report.user_id == user.id,
                Report.status.notin_(("RETURNED", "CLOSED")),
            )
        )
    else:
        statement = (
            select(MatchReview.id)
            .join(Report, Report.id == MatchReview.found_report_id)
            .where(
                MatchReview.lost_report_id == report.id,
                MatchReview.status != "DISMISSED",
                Report.user_id == user.id,
                Report.status.notin_(("RETURNED", "CLOSED")),
            )
        )
    return db.scalar(statement.limit(1)) is not None


def authorized_report_response(report: Report, user: User) -> ReportRead:
    """Hide the other reporter's account identity on cross-owner match details."""
    response = report_response(report)
    if user.role == "CAMPUS_USER" and report.user_id != user.id:
        return response.model_copy(update={"user_id": None, "reporter_name": None})
    return response


def report_response(report: Report) -> ReportRead:
    """Convert a database report into its public API response."""
    report_type = cast(Any, report.type)
    report_status = cast(Any, report.status)

    ai_analysis = report.ai_analysis
    return ReportRead(
        id=report.id,
        user_id=report.user_id,
        type=cast(ReportType, report_type),
        item_name=report.item_name,
        category=report.category,
        brand=report.brand,
        model=report.model,
        color=report.color,
        description=report.description,
        location=report.location,
        date_time=report.date_time,
        image_url=(f"/api/reports/{report.id}/image" if report.type == "FOUND" and report.image_url else report.image_url),
        status=cast(ReportStatus, report_status),
        reporter_name=report.reporter.name if report.reporter else None,
        ai_analysis=report_ai_analysis_response(ai_analysis) if ai_analysis else None,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def report_ai_analysis_response(analysis: ReportAIAnalysis) -> ReportAIAnalysisRead:
    """Return the saved visual suggestions without exposing provider internals."""
    confidence = analysis.field_confidence or {}
    return ReportAIAnalysisRead(
        id=analysis.id,
        report_id=analysis.report_id,
        item_type=AITextField(value=analysis.item_type, confidence=confidence.get("item_type", 0)),
        category=AITextField(value=analysis.category, confidence=confidence.get("category", 0)),
        color=AITextField(value=analysis.color, confidence=confidence.get("color", 0)),
        brand=AITextField(value=analysis.brand, confidence=confidence.get("brand", 0)),
        model=AITextField(value=analysis.model, confidence=confidence.get("model", 0)),
        visible_text=AITextListField(value=analysis.visible_text or [], confidence=confidence.get("visible_text", 0)),
        visual_description=AITextField(
            value=analysis.visual_description,
            confidence=confidence.get("visual_description", 0),
        ),
        distinctive_features=AITextListField(
            value=analysis.distinctive_features or [],
            confidence=confidence.get("distinctive_features", 0),
        ),
        overall_confidence=analysis.overall_confidence,
        provider=analysis.provider,
        analysis_status=analysis.analysis_status,
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
    )


def save_report(
    report_type: ReportType,
    payload: ReportCreate,
    user: User,
    db: Session,
    image_url: str | None = None,
    ai_analysis: FoundImageAnalysis | None = None,
) -> ReportRead:
    """Save a report with its owner taken from the verified current user."""
    report = Report(
        type=report_type,
        item_name=payload.item_name,
        category=payload.category,
        brand=payload.brand,
        model=payload.model,
        color=payload.color,
        description=payload.description,
        location=payload.location,
        date_time=payload.date_time,
        image_url=image_url or (str(payload.image_url) if payload.image_url else None),
        status="OPEN",
        user_id=user.id,
    )
    db.add(report)
    db.flush()
    if report_type == "FOUND" and ai_analysis is not None:
        report.ai_analysis = store_report_analysis(db, report.id, ai_analysis)
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="REPORT_CREATED",
        summary=f"A {report_type.lower()} report was submitted.",
        target_type="report",
        target_id=report.id,
    )
    db.commit()
    db.refresh(report)
    return report_response(report)


@router.post("/api/reports/lost", response_model=ReportRead, status_code=201)
def report_lost(
    payload: ReportCreate,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> ReportRead:
    """Create a lost-item report for a signed-in campus member."""
    return save_report("LOST", payload, user, db)


@router.post(
    "/api/reports/found",
    response_model=ReportRead,
    status_code=201,
    summary="Create a found-item report with an optional photo",
    description=(
        "Campus-user multipart endpoint. A JPEG, PNG, or WebP image up to 5 MB is optional. "
        "If included, the image is stored outside SQLite in the configured upload directory."
    ),
)
async def report_found(
    item_name: Annotated[str, Form(min_length=2, max_length=120)],
    location: Annotated[str, Form(min_length=2, max_length=180)],
    image: Annotated[UploadFile | None, File(description="Optional JPEG, PNG, or WebP image; maximum 5 MB")] = None,
    category: Annotated[str | None, Form(max_length=80)] = None,
    brand: Annotated[str | None, Form(max_length=120)] = None,
    model: Annotated[str | None, Form(max_length=120)] = None,
    color: Annotated[str | None, Form(max_length=80)] = None,
    description: Annotated[str | None, Form(max_length=2000)] = None,
    ai_analysis_token: Annotated[str | None, Form(max_length=16_384)] = None,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
    date_time: datetime | None = Form(default=None),
) -> ReportRead:
    """Create a Found report with an optional validated local image upload."""
    payload = ReportCreate(
        item_name=item_name,
        location=location,
        category=category,
        brand=brand,
        model=model,
        color=color,
        description=description,
        date_time=date_time,
    )
    stored_file = None
    image_url = None
    contents: bytes | None = None
    analysis_result: FoundImageAnalysis | None = None
    if image is not None:
        contents = await image.read(MAX_IMAGE_BYTES + 1)
        if len(contents) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be no larger than 5 MB.")
        extension = image_extension(image.content_type, contents)
        if extension is None:
            raise HTTPException(
                status_code=415,
                detail="Choose a valid JPEG, PNG, or WebP image.",
            )
        filename = f"{uuid4().hex}{extension}"
        FOUND_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_file = FOUND_UPLOAD_DIR / filename
        stored_file.write_bytes(contents)
        image_url = f"/uploads/found_items/{filename}"
        if ai_analysis_token:
            try:
                analysis_result = read_analysis_token(ai_analysis_token, user.id, contents)
            except InvalidAnalysisToken:
                # Expired or mismatched suggestions never prevent manual reporting.
                analysis_result = None
    try:
        return save_report("FOUND", payload, user, db, image_url=image_url, ai_analysis=analysis_result)
    except Exception:
        # Do not leave an image behind if its report could not be saved.
        if stored_file is not None:
            stored_file.unlink(missing_ok=True)
        raise


@router.get("/api/reports/my", response_model=list[ReportRead])
def list_my_reports(
    report_type: ReportType | None = Query(default=None, alias="type"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportRead]:
    """List only the signed-in user's reports, optionally by type."""
    statement = select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc())
    if report_type:
        statement = statement.where(Report.type == report_type)
    return [report_response(report) for report in db.scalars(statement).all()]


@router.get("/api/reports/{report_id}", response_model=ReportRead)
def read_report(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportRead:
    """Show the report to its owner, Office Staff, or platform owner."""
    report = db.get(Report, report_id)
    if report is None or not can_view_report(report, user, db):
        raise HTTPException(status_code=404, detail="Report not found.")
    return authorized_report_response(report, user)


@router.get("/api/reports/{report_id}/image", tags=["reports"], summary="Read a report photo")
def read_report_image(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve a photo only to people allowed to read its report."""
    report = db.get(Report, report_id)
    if report is None or not can_view_report(report, user, db):
        raise HTTPException(status_code=404, detail="Report not found.")
    if report.type != "FOUND" or not report.image_url:
        raise HTTPException(status_code=404, detail="Report photo not found.")

    allowed_content_types = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    image_path = resolve_found_image_path(report.image_url, FOUND_UPLOAD_DIR)
    content_type = allowed_content_types.get(image_path.suffix.lower()) if image_path else None
    if image_path is None or content_type is None:
        raise HTTPException(status_code=404, detail="Report photo not found.")
    return FileResponse(image_path, media_type=content_type)


@router.get("/api/staff/reports", response_model=list[ReportRead], tags=["staff"])
def list_staff_reports(
    report_type: ReportType | None = Query(default=None, alias="type"),
    status: ReportStatus | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=120),
    _: User = Depends(require_roles("STAFF")),
    db: Session = Depends(get_db),
) -> list[ReportRead]:
    """List campus reports for Staff with optional type, status, and text filters."""
    statement = select(Report).order_by(Report.created_at.desc())
    if report_type:
        statement = statement.where(Report.type == report_type)
    if status:
        statement = statement.where(Report.status == status)
    if search:
        contains_search = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Report.item_name.ilike(contains_search),
                Report.category.ilike(contains_search),
                Report.brand.ilike(contains_search),
                Report.color.ilike(contains_search),
                Report.location.ilike(contains_search),
            )
        )
    return [report_response(report) for report in db.scalars(statement).all()]


@router.patch("/api/staff/reports/{report_id}/status", response_model=ReportRead, tags=["staff"])
def update_report_status(
    report_id: int,
    payload: ReportStatusUpdate,
    _: User = Depends(require_roles("STAFF")),
    db: Session = Depends(get_db),
) -> ReportRead:
    """Change a report status. Pydantic restricts the allowed status names."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    validate_report_status_change(db, report, payload.status)
    old_status = report.status
    report.status = payload.status
    if old_status != payload.status and report.user_id is not None:
        notify_user(db, report.user_id, title="Report status updated", message=f"Lost & Found Office Staff changed your {report.type.lower()} report for {report.item_name} to {payload.status.replace('_', ' ').lower()}.", notification_type="REPORT_STATUS_UPDATED", report_id=report.id)
    record_activity(
        db,
        actor_user_id=_.id,
        event_type="REPORT_STATUS_CHANGED",
        summary=f"Report #{report.id} status changed from {old_status} to {payload.status}.",
        target_type="report",
        target_id=report.id,
    )
    db.commit()
    db.refresh(report)
    return report_response(report)

