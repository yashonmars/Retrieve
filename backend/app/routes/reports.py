"""Report creation, owner details, and Staff report-management routes."""

from datetime import datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_roles
from ..database import get_db
from ..image_storage import MAX_IMAGE_BYTES, delete_image, image_extension, load_image, store_image
from ..models import ItemHandover, MatchReview, OwnershipClaim, Report, ReportAIAnalysis, User, current_time
from ..schemas import ReportCreate, ReportEdit, ReportRead, ReportStatus, ReportStatusUpdate, ReportType
from ..schemas_ai import AITextField, AITextListField, FoundImageAnalysis, ReportAIAnalysisRead
from ..services.analysis_storage import store_report_analysis
from ..services.analysis_token import InvalidAnalysisToken, read_analysis_token
from ..services.audit import record_activity
from ..services.notifications import notify_user
from ..services.report_status import validate_report_status_change
from ..services.report_matching import find_potential_matches, persist_match_suggestions
from ..services.report_matching import item_name_similarity, text_similarity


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


def authorized_report_response(report: Report, user: User, db: Session | None = None) -> ReportRead:
    """Hide the other reporter's account identity on cross-owner match details."""
    response = report_response(report)
    if user.role == "CAMPUS_USER" and report.user_id != user.id:
        return response.model_copy(update={"user_id": None, "reporter_name": None, "latitude": None, "longitude": None, "location_accuracy_m": None, "location_source": None, "can_edit": False})
    can_edit = user.role == "CAMPUS_USER" and report.user_id == user.id and report.status not in {"RETURNED", "CLOSED", "CLAIM_PENDING", "CLAIMED"}
    if can_edit and db is not None:
        can_edit = db.scalar(select(OwnershipClaim.id).where(OwnershipClaim.report_id == report.id).limit(1)) is None
        can_edit = can_edit and db.scalar(select(ItemHandover.id).where(ItemHandover.report_id == report.id).limit(1)) is None
    return response.model_copy(update={"can_edit": can_edit})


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
        latitude=report.latitude,
        longitude=report.longitude,
        location_accuracy_m=report.location_accuracy_m,
        location_source=report.location_source,
        campus_landmark=report.campus_landmark,
        date_time=report.date_time,
        image_url=(f"/api/reports/{report.id}/image" if report.type == "FOUND" and report.image_url else report.image_url),
        status=cast(ReportStatus, report_status),
        reporter_name=report.reporter.name if report.reporter else None,
        ai_analysis=report_ai_analysis_response(ai_analysis) if ai_analysis else None,
        created_at=report.created_at,
        updated_at=report.updated_at,
        can_edit=False,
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
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_accuracy_m=payload.location_accuracy_m,
        location_source=payload.location_source,
        campus_landmark=payload.campus_landmark,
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
        "Campus-user multipart endpoint. A JPEG, PNG, or WebP image up to 4 MB is optional. "
        "If included, the image is stored outside SQLite in the configured upload directory."
    ),
)
async def report_found(
    item_name: Annotated[str, Form(min_length=2, max_length=120)],
    location: Annotated[str, Form(min_length=2, max_length=180)],
    image: Annotated[UploadFile | None, File(description="Optional JPEG, PNG, or WebP image; maximum 4 MB")] = None,
    category: Annotated[str | None, Form(max_length=80)] = None,
    brand: Annotated[str | None, Form(max_length=120)] = None,
    model: Annotated[str | None, Form(max_length=120)] = None,
    color: Annotated[str | None, Form(max_length=80)] = None,
    description: Annotated[str | None, Form(max_length=2000)] = None,
    ai_analysis_token: Annotated[str | None, Form(max_length=16_384)] = None,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
    date_time: datetime | None = Form(default=None),
    latitude: float | None = Form(default=None, ge=-90, le=90),
    longitude: float | None = Form(default=None, ge=-180, le=180),
    location_accuracy_m: float | None = Form(default=None, ge=0, le=100_000),
    location_source: str | None = Form(default=None),
    campus_landmark: str | None = Form(default=None, max_length=100),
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
        latitude=latitude,
        longitude=longitude,
        location_accuracy_m=location_accuracy_m,
        location_source=location_source,
        campus_landmark=campus_landmark,
    )
    stored_reference = None
    image_url = None
    contents: bytes | None = None
    analysis_result: FoundImageAnalysis | None = None
    if image is not None:
        contents = await image.read(MAX_IMAGE_BYTES + 1)
        if len(contents) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be no larger than 4 MB.")
        extension = image_extension(image.content_type, contents)
        if extension is None:
            raise HTTPException(
                status_code=415,
                detail="Choose a valid JPEG, PNG, or WebP image.",
            )
        try:
            stored_reference = await store_image("found_items", extension, image.content_type or "", contents)
        except Exception:
            raise HTTPException(
                status_code=503,
                detail="Image storage is temporarily unavailable. Please try again.",
            ) from None
        image_url = stored_reference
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
        if stored_reference is not None:
            try:
                await delete_image(stored_reference, "found_items")
            except Exception:
                pass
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
    return authorized_report_response(report, user, db)


def _editable_report(db: Session, report_id: int, user: User) -> Report:
    report = db.get(Report, report_id)
    if report is None or report.user_id != user.id or user.role != "CAMPUS_USER":
        raise HTTPException(status_code=404, detail="Report not found.")
    if report.status in {"RETURNED", "CLOSED", "CLAIM_PENDING", "CLAIMED"}:
        raise HTTPException(status_code=409, detail="This report can no longer be edited.")
    if db.scalar(select(OwnershipClaim.id).where(OwnershipClaim.report_id == report.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="A claim has been submitted for this item, so report details are locked.")
    if db.scalar(select(ItemHandover.id).where(ItemHandover.report_id == report.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="This report is part of a handover and can no longer be edited.")
    return report


async def _apply_owner_report_edit(db: Session, report: Report, user: User, changes: dict[str, Any], replacement_image: tuple[str, str, bytes] | None = None, remove_image: bool = False) -> ReportRead:
    old_image_url = report.image_url
    new_image_reference = None
    if replacement_image is not None:
        extension, content_type, contents = replacement_image
        try:
            new_image_reference = await store_image("found_items", extension, content_type, contents)
        except Exception:
            raise HTTPException(status_code=503, detail="Image storage is temporarily unavailable. Please try again.") from None
        changes["image_url"] = new_image_reference
    elif remove_image:
        changes["image_url"] = None

    changed_fields = {key for key, value in changes.items() if getattr(report, key) != value}
    if not changed_fields and new_image_reference is None:
        return authorized_report_response(report, user, db)
    matching_fields = {"item_name", "category", "brand", "model", "color", "description", "location", "date_time", "latitude", "longitude", "location_accuracy_m", "campus_landmark"}
    image_changed = "image_url" in changed_fields
    try:
        for key in changed_fields:
            setattr(report, key, changes[key])
        report.updated_at = current_time()
        if image_changed and report.type == "FOUND":
            # A vision result describes only the previous photo.
            report.ai_analysis = None
        record_activity(db, actor_user_id=user.id, event_type="REPORT_UPDATED", summary=f"A campus user edited their {report.type.lower()} report.", target_type="report", target_id=report.id)
        if changed_fields & matching_fields:
            suggestions = find_potential_matches(db, report.id)
            persist_match_suggestions(db, suggestions, report.id)
        db.commit()
        db.refresh(report)
    except Exception:
        db.rollback()
        if new_image_reference is not None:
            try:
                await delete_image(new_image_reference, "found_items")
            except Exception:
                pass
        raise
    if image_changed and old_image_url:
        try:
            await delete_image(old_image_url, "found_items")
        except Exception:
            pass
    return authorized_report_response(report, user, db)


@router.get("/api/reports/duplicates/check", summary="Find possible duplicate active reports")
def duplicate_report_check(
    report_type: ReportType = Query(alias="type"),
    item_name: str = Query(min_length=2, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    _: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    candidates = db.scalars(select(Report).where(Report.type == report_type, Report.status.in_(("OPEN", "UNDER_REVIEW", "MATCHED"))).order_by(Report.created_at.desc()).limit(250)).all()
    matches = []
    for row in candidates:
        item_score = item_name_similarity(item_name, row.item_name)
        category_score = text_similarity(category, row.category)
        if item_score >= 0.68 or (item_score >= 0.45 and category_score >= 0.7):
            matches.append({"id": row.id, "type": row.type, "item_name": row.item_name, "category": row.category, "color": row.color, "campus_area": row.campus_landmark or "Bennett University campus", "score": round(item_score * 100)})
    return {"matches": sorted(matches, key=lambda item: int(item["score"]), reverse=True)[:5]}


@router.patch("/api/reports/{report_id}", response_model=ReportRead)
async def edit_lost_report(
    report_id: int,
    payload: ReportEdit,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> ReportRead:
    """Edit the owner's Lost report while it remains eligible for edits."""
    report = _editable_report(db, report_id, user)
    if report.type != "LOST":
        raise HTTPException(status_code=409, detail="Found reports use the photo-aware edit endpoint.")
    changes = payload.model_dump(exclude_unset=True)
    # Pydantic's HttpUrl is a URL object; the SQLite text column expects a string.
    if changes.get("image_url") is not None:
        changes["image_url"] = str(changes["image_url"])
    return await _apply_owner_report_edit(db, report, user, changes)


@router.patch("/api/reports/{report_id}/found", response_model=ReportRead, summary="Edit an eligible Found report")
async def edit_found_report(
    report_id: int,
    request: Request,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
    item_name: str | None = Form(default=None, min_length=2, max_length=120),
    location: str | None = Form(default=None, min_length=2, max_length=180),
    category: str | None = Form(default=None, max_length=80),
    brand: str | None = Form(default=None, max_length=120),
    model: str | None = Form(default=None, max_length=120),
    color: str | None = Form(default=None, max_length=80),
    description: str | None = Form(default=None, max_length=2000),
    date_time: datetime | None = Form(default=None),
    clear_date_time: bool = Form(default=False),
    latitude: float | None = Form(default=None, ge=-90, le=90),
    longitude: float | None = Form(default=None, ge=-180, le=180),
    location_accuracy_m: float | None = Form(default=None, ge=0, le=100_000),
    location_source: str | None = Form(default=None),
    campus_landmark: str | None = Form(default=None, max_length=100),
    image: UploadFile | None = File(default=None),
    remove_image: bool = Form(default=False),
    clear_coordinates: bool = Form(default=False),
) -> ReportRead:
    report = _editable_report(db, report_id, user)
    if report.type != "FOUND":
        raise HTTPException(status_code=409, detail="This endpoint edits Found reports only.")
    changes: dict[str, Any] = {}
    submitted_keys = set((await request.form()).keys())
    for key, value in {
        "item_name": item_name, "location": location, "category": category, "brand": brand,
        "model": model, "color": color, "description": description, "date_time": date_time,
        "latitude": latitude, "longitude": longitude, "location_accuracy_m": location_accuracy_m,
        "location_source": location_source, "campus_landmark": campus_landmark,
    }.items():
        if key in submitted_keys:
            changes[key] = value
    if clear_date_time:
        changes["date_time"] = None
    # Form fields that are omitted should stay as-is; empty optional values clear a field.
    if ("latitude" in submitted_keys) != ("longitude" in submitted_keys):
        raise HTTPException(status_code=422, detail="Latitude and longitude must be updated together.")
    if "latitude" in submitted_keys and latitude is None and longitude is None:
        changes.update({"latitude": None, "longitude": None, "location_accuracy_m": None, "location_source": None})
    if clear_coordinates:
        changes.update({"latitude": None, "longitude": None, "location_accuracy_m": None, "location_source": "MANUAL"})
    if location_source not in {None, "DEVICE", "MANUAL"}:
        raise HTTPException(status_code=422, detail="Location source is invalid.")
    final_latitude = changes.get("latitude", report.latitude)
    final_longitude = changes.get("longitude", report.longitude)
    final_source = changes.get("location_source", report.location_source)
    if (final_latitude is None) != (final_longitude is None):
        raise HTTPException(status_code=422, detail="Latitude and longitude must be provided together.")
    if final_latitude is not None and final_source != "DEVICE":
        raise HTTPException(status_code=422, detail="Coordinates must be marked as device-reported.")
    contents: bytes | None = None
    extension: str | None = None
    if image is not None:
        contents = await image.read(MAX_IMAGE_BYTES + 1)
        if len(contents) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be no larger than 4 MB.")
        extension = image_extension(image.content_type, contents)
        if extension is None:
            raise HTTPException(status_code=415, detail="Choose a valid JPEG, PNG, or WebP image.")
    return await _apply_owner_report_edit(db, report, user, changes, (extension, image.content_type or "", contents) if extension and contents else None, remove_image)


@router.get("/api/reports/{report_id}/image", tags=["reports"], summary="Read a report photo")
async def read_report_image(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Serve a photo only to people allowed to read its report."""
    report = db.get(Report, report_id)
    if report is None or not can_view_report(report, user, db):
        raise HTTPException(status_code=404, detail="Report not found.")
    if report.type != "FOUND" or not report.image_url:
        raise HTTPException(status_code=404, detail="Report photo not found.")

    try:
        stored_image = await load_image(report.image_url, "found_items")
    except Exception:
        raise HTTPException(status_code=503, detail="Report photo is temporarily unavailable.") from None
    if stored_image is None:
        raise HTTPException(status_code=404, detail="Report photo not found.")
    contents, content_type = stored_image
    if image_extension(content_type, contents) is None:
        raise HTTPException(status_code=404, detail="Report photo not found.")
    return Response(
        contents,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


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

