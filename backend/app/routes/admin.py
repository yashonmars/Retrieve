"""Owner-only platform overview and management endpoints."""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.auth import hash_password, require_roles
from backend.app.database import get_db
from backend.app.image_storage import MAX_IMAGE_BYTES
from backend.app.models import (
    ActivityLog,
    MatchReview,
    OwnershipClaim,
    PlatformNotification,
    PlatformSetting,
    Report,
    User,
)
from backend.app.services.notifications import notify_user
from backend.app.services.report_status import validate_report_status_change
from backend.app.schemas import (
    ActivityRead,
    AdminDashboardRead,
    AdminEmailDeliveryLogRead,
    AdminEmailStatusRead,
    AdminEmailTestRead,
    AdminSettingsRead,
    AdminSettingsUpdate,
    AdminUserRead,
    AdminUserUpdate,
    ClaimRead,
    ClaimStatusUpdate,
    EvidenceRequest,
    NotificationCreate,
    NotificationRead,
    PotentialMatchRead,
    PotentialMatchUpdate,
    ReportRead,
    ReportStatusUpdate,
    StaffCreate,
)
from backend.app.services.audit import record_activity
from backend.app.services.ownership_verification import validate_claim_decision
from backend.app.services.report_matching import match_responses as scored_match_responses
from backend.app.routes.reports import report_response
from backend.app.rate_limit import limit_request
from backend.app.services.email import (
    EmailNotConfigured,
    check_smtp_connection,
    get_smtp_settings,
    list_smtp_delivery_logs,
    mask_email_address,
    send_test_email,
    smtp_error_code,
)


router = APIRouter(prefix="/api/admin", tags=["platform admin"])
public_notifications_router = APIRouter(
    prefix="/api/notifications",
    tags=["notifications"],
)
ADMIN_ROLES = ("MAIN_ADMIN", "SECONDARY_ADMIN")


class BaseAdminRoutes(ABC):
    """Abstract API surface for the owner-only admin operations."""

    @abstractmethod
    def dashboard(self, admin: User, db: Session) -> AdminDashboardRead:
        """Return the platform overview metrics and recent activity."""
        raise NotImplementedError

    @abstractmethod
    def create_staff(
        self,
        payload: StaffCreate,
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        """Create a new office staff account."""
        raise NotImplementedError

    @abstractmethod
    def list_platform_admins(self, admin: User, db: Session) -> list[AdminUserRead]:
        """List owner and secondary admin accounts."""
        raise NotImplementedError

    @abstractmethod
    def update_secondary_admin(
        self,
        payload: dict[str, bool],
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        """Enable or disable the secondary admin account."""
        raise NotImplementedError

    @abstractmethod
    def list_users(
        self,
        search: str | None,
        role: str | None,
        active: bool | None,
        offset: int,
        limit: int,
        admin: User,
        db: Session,
    ) -> list[AdminUserRead]:
        """Search and paginate platform users."""
        raise NotImplementedError

    @abstractmethod
    def update_user(
        self,
        user_id: int,
        payload: AdminUserUpdate,
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        """Update a user role or active status."""
        raise NotImplementedError

    @abstractmethod
    def list_reports(
        self,
        report_type: str | None,
        status: str | None,
        search: str | None,
        admin: User,
        db: Session,
    ) -> list[ReportRead]:
        """List platform reports with optional filters."""
        raise NotImplementedError

    @abstractmethod
    def update_report(
        self,
        report_id: int,
        payload: ReportStatusUpdate,
        admin: User,
        db: Session,
    ) -> ReportRead:
        """Update the state of a report by the admin."""
        raise NotImplementedError

    @abstractmethod
    def list_matches(self, admin: User, db: Session) -> list[PotentialMatchRead]:
        """List suggested lost/found report matches."""
        raise NotImplementedError

    @abstractmethod
    def update_match_review(
        self,
        lost_report_id: int,
        found_report_id: int,
        payload: PotentialMatchUpdate,
        admin: User,
        db: Session,
    ) -> PotentialMatchRead:
        """Confirm or dismiss a potential match recommendation."""
        raise NotImplementedError

    @abstractmethod
    def list_claims(
        self,
        status: str | None,
        admin: User,
        db: Session,
    ) -> list[ClaimRead]:
        """List ownership claims submitted by users."""
        raise NotImplementedError

    @abstractmethod
    def update_claim(
        self,
        claim_id: int,
        payload: ClaimStatusUpdate,
        admin: User,
        db: Session,
    ) -> ClaimRead:
        """Review and resolve a submitted ownership claim."""
        raise NotImplementedError

    @abstractmethod
    def analytics(self, admin: User, db: Session) -> dict[str, object]:
        """Return summary analytics for recovery and reporting trends."""
        raise NotImplementedError

    @abstractmethod
    def list_activity(
        self,
        limit: int,
        admin: User,
        db: Session,
    ) -> list[ActivityRead]:
        """List recent administrative activity logs."""
        raise NotImplementedError

    @abstractmethod
    def read_settings(self, admin: User, db: Session) -> AdminSettingsRead:
        """Return the platform settings visible to admins."""
        raise NotImplementedError

    @abstractmethod
    def update_settings(
        self,
        payload: AdminSettingsUpdate,
        admin: User,
        db: Session,
    ) -> AdminSettingsRead:
        """Update the platform settings controlled by the main admin."""
        raise NotImplementedError

    @abstractmethod
    def list_notifications(self, admin: User, db: Session) -> list[NotificationRead]:
        """List all platform notifications."""
        raise NotImplementedError

    @abstractmethod
    def create_notification(
        self,
        payload: NotificationCreate,
        admin: User,
        db: Session,
    ) -> NotificationRead:
        """Create a new public platform notification."""
        raise NotImplementedError

    @abstractmethod
    def update_notification(
        self,
        notification_id: int,
        payload: dict[str, bool],
        admin: User,
        db: Session,
    ) -> NotificationRead:
        """Activate or deactivate an existing platform notification."""
        raise NotImplementedError

    @abstractmethod
    def active_notifications(self, db: Session) -> list[NotificationRead]:
        """Return all currently active public notifications."""
        raise NotImplementedError


class AdminRoutes(BaseAdminRoutes):
    """Concrete owner admin route implementation that delegates to the router handlers."""

    def dashboard(self, admin: User, db: Session) -> AdminDashboardRead:
        return dashboard(admin, db)

    def create_staff(
        self,
        payload: StaffCreate,
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        return create_staff(payload, admin, db)

    def list_platform_admins(self, admin: User, db: Session) -> list[AdminUserRead]:
        return list_platform_admins(admin, db)

    def update_secondary_admin(
        self,
        payload: dict[str, bool],
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        return update_secondary_admin(payload, admin, db)

    def list_users(
        self,
        search: str | None,
        role: str | None,
        active: bool | None,
        offset: int,
        limit: int,
        admin: User,
        db: Session,
    ) -> list[AdminUserRead]:
        return list_users(search, role, active, offset, limit, admin, db)

    def update_user(
        self,
        user_id: int,
        payload: AdminUserUpdate,
        admin: User,
        db: Session,
    ) -> AdminUserRead:
        return update_user(user_id, payload, admin, db)

    def list_reports(
        self,
        report_type: str | None,
        status: str | None,
        search: str | None,
        admin: User,
        db: Session,
    ) -> list[ReportRead]:
        return list_reports(report_type, status, search, admin, db)

    def update_report(
        self,
        report_id: int,
        payload: ReportStatusUpdate,
        admin: User,
        db: Session,
    ) -> ReportRead:
        return update_report(report_id, payload, admin, db)

    def list_matches(self, admin: User, db: Session) -> list[PotentialMatchRead]:
        return list_matches(admin, db)

    def update_match_review(
        self,
        lost_report_id: int,
        found_report_id: int,
        payload: PotentialMatchUpdate,
        admin: User,
        db: Session,
    ) -> PotentialMatchRead:
        return update_match_review(lost_report_id, found_report_id, payload, admin, db)

    def list_claims(
        self,
        status: str | None,
        admin: User,
        db: Session,
    ) -> list[ClaimRead]:
        return list_claims(status, admin, db)

    def update_claim(
        self,
        claim_id: int,
        payload: ClaimStatusUpdate,
        admin: User,
        db: Session,
    ) -> ClaimRead:
        return update_claim(claim_id, payload, admin, db)

    def analytics(self, admin: User, db: Session) -> dict[str, object]:
        return analytics(admin, db)

    def list_activity(
        self,
        limit: int,
        admin: User,
        db: Session,
    ) -> list[ActivityRead]:
        return list_activity(limit, admin, db)

    def read_settings(self, admin: User, db: Session) -> AdminSettingsRead:
        return read_settings(admin, db)

    def update_settings(
        self,
        payload: AdminSettingsUpdate,
        admin: User,
        db: Session,
    ) -> AdminSettingsRead:
        return update_settings(payload, admin, db)

    def list_notifications(self, admin: User, db: Session) -> list[NotificationRead]:
        return list_notifications(admin, db)

    def create_notification(
        self,
        payload: NotificationCreate,
        admin: User,
        db: Session,
    ) -> NotificationRead:
        return create_notification(payload, admin, db)

    def update_notification(
        self,
        notification_id: int,
        payload: dict[str, bool],
        admin: User,
        db: Session,
    ) -> NotificationRead:
        return update_notification(notification_id, payload, admin, db)

    def active_notifications(self, db: Session) -> list[NotificationRead]:
        return active_notifications(db)


admin_routes = AdminRoutes()


def match_responses(
    db: Session,
    *,
    persist: bool = False,
    include_review_note: bool = False,
) -> list[PotentialMatchRead]:
    """Use the shared Stage 9 scorer for owner APIs and dashboard counts."""
    return scored_match_responses(db, persist=persist, include_review_note=include_review_note)


def activity_response(db: Session, activity: ActivityLog) -> ActivityRead:
    """Build a serialized activity record for admin responses."""
    actor = db.get(User, activity.actor_user_id) if activity.actor_user_id else None
    return ActivityRead(
        id=activity.id,
        actor_name=actor.name if actor else None,
        event_type=activity.event_type,
        target_type=activity.target_type,
        target_id=activity.target_id,
        summary=activity.summary,
        created_at=activity.created_at,
    )


def claim_response(claim: OwnershipClaim, report: Report, claimant: User) -> ClaimRead:
    """Build a serialized ownership claim payload for admin review."""
    return ClaimRead(
        id=claim.id,
        report_id=report.id,
        item_name=report.item_name,
        claimant_id=claimant.id,
        claimant_name=claimant.name,
        claimant_email=claimant.email,
        message=claim.message,
        status=cast(Any, claim.status),
        review_note=claim.review_note,
        evidence_request=claim.evidence_request,
        evidence_response=claim.evidence_response,
        ownership_details=claim.ownership_details,
        verification_checks=claim.verification_checks or [],
        created_at=claim.created_at,
        updated_at=claim.updated_at,
    )


def admin_user_response(user: User) -> AdminUserRead:
    """Build a serialized admin-user payload."""
    return AdminUserRead(
        id=user.id,
        name=user.name,
        email=user.email,
        role=cast(Any, user.role),
        campus_affiliation=cast(Any, user.campus_affiliation),
        is_active=user.is_active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def notification_response(notification: PlatformNotification) -> NotificationRead:
    """Build a serialized platform notification payload."""
    return NotificationRead(
        id=notification.id,
        title=notification.title,
        message=notification.message,
        is_active=notification.is_active,
        created_at=notification.created_at,
    )


@router.get("/dashboard", response_model=AdminDashboardRead)
def dashboard(
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> AdminDashboardRead:
    """Return platform-wide counts and recent recorded actions."""
    users = db.scalars(select(User)).all()
    reports = db.scalars(select(Report)).all()
    claims = db.scalars(select(OwnershipClaim)).all()

    total_users = len(users)
    campus_users = sum(1 for user in users if user.role == "CAMPUS_USER")
    office_staff = sum(1 for user in users if user.role == "STAFF")
    lost_count = sum(1 for report in reports if report.type == "LOST")
    found_count = sum(1 for report in reports if report.type == "FOUND")
    successful_returns = sum(
        1
        for report in reports
        if report.type == "FOUND" and report.status == "RETURNED"
    )
    pending_claims = sum(
        1
        for claim in claims
        if claim.status in ("PENDING", "UNDER_REVIEW")
    )
    active_reports = sum(
        1
        for report in reports
        if report.status in ("OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED")
    )
    matches = match_responses(db)
    recovery_rate = round(successful_returns / found_count * 100, 1) if found_count else 0.0
    recent = (
        db.scalars(
            select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(8)
        )
        .all()
    )
    return AdminDashboardRead(
        total_users=total_users,
        campus_users=campus_users,
        office_staff=office_staff,
        total_lost_reports=lost_count,
        total_found_reports=found_count,
        potential_matches=sum(match.review_status == "POTENTIAL" for match in matches),
        successful_returns=successful_returns,
        pending_claims=pending_claims,
        active_reports=active_reports,
        recovery_rate=recovery_rate,
        recent_activity=[activity_response(db, item) for item in recent],
    )


@router.post("/staff", response_model=AdminUserRead, status_code=201)
def create_staff(
    payload: StaffCreate,
    admin: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AdminUserRead:
    """Provision an Office Staff account. Public registration cannot create Staff."""
    email = str(payload.email).strip().lower()
    if email in {"yashonmars@gmail.com", "omyadav120910@gmail.com"}:
        raise HTTPException(
            status_code=409,
            detail="That email address is reserved for a platform Admin.",
        )
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(
            status_code=409,
            detail="An account with that email already exists.",
        )
    staff = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="STAFF",
        email_verified=True,
    )
    db.add(staff)
    db.flush()
    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="STAFF_CREATED",
        summary=f"Office Staff account #{staff.id} was created.",
        target_type="user",
        target_id=staff.id,
    )
    db.commit()
    db.refresh(staff)
    return admin_user_response(staff)


@router.get("/admin-management", response_model=list[AdminUserRead])
def list_platform_admins(
    _: User = Depends(require_roles("MAIN_ADMIN")),
    db: Session = Depends(get_db),
) -> list[AdminUserRead]:
    """The Main Admin alone can inspect the two fixed owner accounts."""
    admins = db.scalars(
        select(User)
        .where(User.role.in_(("MAIN_ADMIN", "SECONDARY_ADMIN")))
        .order_by(User.role)
    ).all()
    return [admin_user_response(u) for u in admins]


@router.patch("/admin-management/secondary", response_model=AdminUserRead)
def update_secondary_admin(
    payload: dict[str, bool],
    main_admin: User = Depends(require_roles("MAIN_ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserRead:
    """Main Admin may activate or deactivate the fixed Secondary Admin."""
    active = payload.get("is_active")
    if not isinstance(active, bool) or set(payload) != {"is_active"}:
        raise HTTPException(
            status_code=422,
            detail="Only the Secondary Admin active state can be changed.",
        )
    secondary = db.scalar(select(User).where(User.role == "SECONDARY_ADMIN"))
    if secondary is None:
        raise HTTPException(
            status_code=404,
            detail="Secondary Admin has not been provisioned yet.",
        )
    secondary.is_active = active
    record_activity(
        db,
        actor_user_id=main_admin.id,
        event_type="SECONDARY_ADMIN_UPDATED",
        summary=(
            f"Secondary Admin account was {'activated' if active else 'deactivated'}."
        ),
        target_type="user",
        target_id=secondary.id,
    )
    db.commit()
    db.refresh(secondary)
    return admin_user_response(secondary)


@router.get("/users", response_model=list[AdminUserRead])
def list_users(
    search: str | None = Query(default=None, min_length=1, max_length=120),
    role: str | None = Query(
        default=None,
        pattern="^(CAMPUS_USER|STAFF|MAIN_ADMIN|SECONDARY_ADMIN)$",
    ),
    active: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=250),
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> list[AdminUserRead]:
    """Search accounts without returning password hashes or bearer tokens."""
    statement = (
        select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)
    )
    if role:
        statement = statement.where(User.role == role)
    if active is not None:
        statement = statement.where(User.is_active.is_(active))
    if search:
        needle = f"%{search.strip()}%"
        statement = statement.where(
            or_(User.name.ilike(needle), User.email.ilike(needle))
        )
    users = db.scalars(statement).all()
    return [admin_user_response(user) for user in users]


@router.patch("/users/{user_id}", response_model=AdminUserRead)
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    admin: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserRead:
    """Activate/deactivate a campus or Staff account, or change between those roles."""
    if payload.role is None and payload.is_active is None:
        raise HTTPException(
            status_code=422,
            detail="Choose an account role or active state to change.",
        )
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role in ("MAIN_ADMIN", "SECONDARY_ADMIN"):
        raise HTTPException(
            status_code=403,
            detail="Owner accounts cannot be changed from this screen.",
        )
    if user.id == admin.id and (payload.is_active is False or payload.role is not None):
        raise HTTPException(
            status_code=403,
            detail="You cannot deactivate or change your own owner account.",
        )

    changes: list[str] = []
    if payload.role is not None and payload.role != user.role:
        user.role = payload.role
        user.campus_affiliation = "OTHER" if payload.role == "CAMPUS_USER" else None
        changes.append(f"role changed to {payload.role}")
    if payload.is_active is not None and payload.is_active != user.is_active:
        user.is_active = payload.is_active
        changes.append("account activated" if payload.is_active else "account deactivated")
    if changes:
        record_activity(
            db,
            actor_user_id=admin.id,
            event_type="USER_UPDATED",
            summary=f"Account #{user.id}: {', '.join(changes)}.",
            target_type="user",
            target_id=user.id,
        )
    db.commit()
    db.refresh(user)
    return admin_user_response(user)


@router.get("/reports", response_model=list[ReportRead])
def list_reports(
    report_type: str | None = Query(default=None, alias="type", pattern="^(LOST|FOUND)$"),
    status: str | None = Query(
        default=None,
        pattern="^(OPEN|UNDER_REVIEW|MATCHED|CLAIM_PENDING|CLAIMED|RETURNED|CLOSED)$",
    ),
    search: str | None = Query(default=None, min_length=1, max_length=120),
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> list[ReportRead]:
    """List Lost and Found reports for owner oversight with useful filters."""
    statement = select(Report).order_by(Report.created_at.desc())
    if report_type:
        statement = statement.where(Report.type == report_type)
    if status:
        statement = statement.where(Report.status == status)
    if search:
        needle = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Report.item_name.ilike(needle),
                Report.category.ilike(needle),
                Report.location.ilike(needle),
                Report.brand.ilike(needle),
            )
        )
    return [report_response(report) for report in db.scalars(statement).all()]


@router.patch("/reports/{report_id}/status", response_model=ReportRead)
def update_report(
    report_id: int,
    payload: ReportStatusUpdate,
    admin: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> ReportRead:
    """Update a report from the owner console and record the change."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    validate_report_status_change(db, report, payload.status)
    previous = report.status
    report.status = payload.status
    if previous != payload.status and report.user_id is not None:
        notify_user(db, report.user_id, title="Report status updated", message=f"An administrator changed your {report.type.lower()} report for {report.item_name} to {payload.status.replace('_', ' ').lower()}.", notification_type="REPORT_STATUS_UPDATED", report_id=report.id)
    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="ADMIN_REPORT_UPDATED",
        summary=(
            f"Report #{report.id} status changed from {previous} to {payload.status}."
        ),
        target_type="report",
        target_id=report.id,
    )
    db.commit()
    db.refresh(report)
    return report_response(report)


@router.get("/matches", response_model=list[PotentialMatchRead])
def list_matches(
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> list[PotentialMatchRead]:
    """List ranked possible matches and keep one row per current report pair."""
    matches = match_responses(db, persist=True, include_review_note=True)
    db.commit()
    return matches


@router.patch("/matches/{lost_report_id}/{found_report_id}", response_model=PotentialMatchRead)
def update_match_review(
    lost_report_id: int,
    found_report_id: int,
    payload: PotentialMatchUpdate,
    admin: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> PotentialMatchRead:
    """Mark a suggestion as reviewed or dismiss it; this never verifies ownership."""
    suggestions = match_responses(db, persist=True, include_review_note=True)
    suggestion = next((item for item in suggestions if item.lost_report_id == lost_report_id and item.found_report_id == found_report_id), None)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Potential report pair not found.")
    review = db.scalar(
        select(MatchReview).where(
            MatchReview.lost_report_id == lost_report_id,
            MatchReview.found_report_id == found_report_id,
        )
    )
    if review is None:
        raise HTTPException(status_code=404, detail="Potential report pair not found.")
    review.status = {"SUGGESTED": "POTENTIAL", "REVIEWED": "CONFIRMED"}.get(payload.status, payload.status)
    review.reviewed_by_id = admin.id
    if payload.review_note is not None:
        review.review_note = payload.review_note.strip()[:300] or None
    db.flush()
    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="MATCH_REVIEWED",
        summary=f"Possible-match pair Lost #{lost_report_id} and Found #{found_report_id} marked {review.status}.",
        target_type="match",
        target_id=review.id,
    )
    db.commit()
    updated = next((item for item in match_responses(db, include_review_note=True) if item.lost_report_id == lost_report_id and item.found_report_id == found_report_id), None)
    if updated is None:
        raise HTTPException(status_code=404, detail="Potential report pair is no longer active.")
    return updated


@router.get("/claims", response_model=list[ClaimRead])
def list_claims(
    status: str | None = Query(
        default=None,
        pattern="^(PENDING|UNDER_REVIEW|APPROVED|REJECTED)$",
    ),
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> list[ClaimRead]:
    """List ownership claims for the owner to oversee."""
    statement = (
        select(OwnershipClaim, Report, User)
        .join(Report, OwnershipClaim.report_id == Report.id)
        .join(User, OwnershipClaim.claimant_id == User.id)
        .order_by(OwnershipClaim.created_at.desc())
    )
    if status:
        statement = statement.where(OwnershipClaim.status == status)
    return [
        claim_response(claim, report, claimant)
        for claim, report, claimant in db.execute(statement).all()
    ]


@router.patch("/claims/{claim_id}", response_model=ClaimRead)
def update_claim(
    claim_id: int,
    payload: ClaimStatusUpdate,
    admin: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> ClaimRead:
    """Set the review state of an ownership claim."""
    result = db.execute(
        select(OwnershipClaim, Report, User)
        .join(Report, OwnershipClaim.report_id == Report.id)
        .join(User, OwnershipClaim.claimant_id == User.id)
        .where(OwnershipClaim.id == claim_id)
    ).first()
    if result is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    claim, report, claimant = result
    checks = validate_claim_decision(db, claim, report, payload)
    prior_status = claim.status
    claim.status = payload.status
    claim.review_note = (payload.review_note or "").strip() or None
    claim.verification_checks = checks
    claim.reviewed_by_id = admin.id if payload.status != "PENDING" else None
    if payload.status == "APPROVED":
        report.status = "CLAIMED"
        if prior_status != "APPROVED":
            notify_user(db, claimant.id, title="Ownership claim approved", message=f"Your claim for {report.item_name} was approved. Lost & Found Office Staff will arrange collection.", notification_type="CLAIM_APPROVED", report_id=report.id, claim_id=claim.id)
    elif payload.status == "REJECTED" and report.status == "CLAIM_PENDING":
        other_active = db.scalar(select(OwnershipClaim.id).where(OwnershipClaim.report_id == report.id, OwnershipClaim.id != claim.id, OwnershipClaim.status.in_(("PENDING", "UNDER_REVIEW"))))
        if not other_active:
            report.status = "OPEN"
    if payload.status == "REJECTED" and prior_status != "REJECTED":
        notify_user(db, claimant.id, title="Ownership claim update", message=f"Your claim for {report.item_name} was not approved. Check the claim details for the review note.", notification_type="CLAIM_REJECTED", report_id=report.id, claim_id=claim.id)
    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="CLAIM_REVIEWED",
        summary=(
            f"Ownership claim #{claim.id} was marked {payload.status}."
        ),
        target_type="claim",
        target_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    return claim_response(claim, report, claimant)


@router.post("/claims/{claim_id}/request-evidence", response_model=ClaimRead)
def admin_request_claim_evidence(
    claim_id: int,
    payload: EvidenceRequest,
    admin: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ClaimRead:
    """Let an authorized Admin ask a claimant for more ownership information."""
    result = db.execute(
        select(OwnershipClaim, Report, User)
        .join(Report, OwnershipClaim.report_id == Report.id)
        .join(User, OwnershipClaim.claimant_id == User.id)
        .where(OwnershipClaim.id == claim_id)
    ).first()
    if result is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    claim, report, claimant = result
    if claim.status not in ("PENDING", "UNDER_REVIEW"):
        raise HTTPException(status_code=409, detail="Additional information can only be requested for an active claim.")
    claim.evidence_request = payload.request.strip()
    claim.status = "UNDER_REVIEW"
    claim.reviewed_by_id = admin.id
    notify_user(db, claimant.id, title="Additional information requested", message=f"An administrator requested more information about your claim for {report.item_name}.", notification_type="CLAIM_EVIDENCE_REQUESTED", report_id=report.id, claim_id=claim.id)
    record_activity(db, actor_user_id=admin.id, event_type="CLAIM_EVIDENCE_REQUESTED", summary=f"Additional ownership information was requested for claim #{claim.id}.", target_type="claim", target_id=claim.id)
    db.commit()
    db.refresh(claim)
    return claim_response(claim, report, claimant)


@router.get("/analytics")
def analytics(
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return recent monthly counts for simple recovery charts."""
    since = datetime.now(timezone.utc) - timedelta(days=183)
    rows = db.execute(
        select(Report.created_at, Report.type, Report.status).where(
            Report.created_at >= since
        )
    ).all()
    months: dict[str, dict[str, int | str]] = {}
    for created_at, report_type, status in rows:
        month = created_at.strftime("%Y-%m") if created_at else None
        if month is None:
            continue
        entry = months.setdefault(month, {"month": month, "lost": 0, "found": 0, "returned": 0})
        if report_type == "LOST":
            entry["lost"] = int(entry["lost"]) + 1
        else:
            entry["found"] = int(entry["found"]) + 1
            if status == "RETURNED":
                entry["returned"] = int(entry["returned"]) + 1
    return {"months": list(months.values())}


@router.get("/activity", response_model=list[ActivityRead])
def list_activity(
    limit: int = Query(default=100, ge=1, le=250),
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> list[ActivityRead]:
    """Return recent account and report events recorded by Retrieve."""
    events = db.scalars(
        select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit)
    ).all()
    return [activity_response(db, event) for event in events]


@router.get("/settings", response_model=AdminSettingsRead)
def read_settings(
    _: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")),
    db: Session = Depends(get_db),
) -> AdminSettingsRead:
    """Show safe runtime facts; secret values remain in the environment."""
    setting = db.get(PlatformSetting, "campus_registration_enabled")
    return AdminSettingsRead(
        application_name="Retrieve",
        database="SQLite",
        image_upload_limit_mb=MAX_IMAGE_BYTES // (1024 * 1024),
        accepted_image_types=["JPEG", "PNG", "WebP"],
        campus_registration_enabled=setting.value.lower() == "true" if setting else True,
    )


@router.patch("/settings", response_model=AdminSettingsRead)
def update_settings(
    payload: AdminSettingsUpdate,
    admin: User = Depends(require_roles("MAIN_ADMIN")),
    db: Session = Depends(get_db),
) -> AdminSettingsRead:
    """Main Admin controls the public campus signup switch; Staff and Secondary Admin cannot edit it."""
    setting = db.get(PlatformSetting, "campus_registration_enabled")
    if setting is None:
        setting = PlatformSetting(
            key="campus_registration_enabled",
            value=str(payload.campus_registration_enabled).lower(),
        )
        db.add(setting)
    else:
        setting.value = str(payload.campus_registration_enabled).lower()
    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="PLATFORM_SETTING_UPDATED",
        summary=(
            f"Campus registration was {'enabled' if payload.campus_registration_enabled else 'disabled'}."
        ),
        target_type="setting",
        target_id=None,
    )
    db.commit()
    return read_settings(admin, db)


@router.get("/email/status", response_model=AdminEmailStatusRead)
def email_service_status(
    _: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AdminEmailStatusRead:
    """Show safe SMTP health and recent Admin test-mail outcomes."""
    settings = None
    try:
        settings = get_smtp_settings()
    except EmailNotConfigured:
        pass

    configured = settings is not None
    available = False
    error_code = None
    if settings is not None:
        try:
            check_smtp_connection(settings)
            available = True
        except Exception as error:
            error_code = smtp_error_code(error)

    events = db.scalars(
        select(ActivityLog)
        .where(
            ActivityLog.target_type == "email_test",
            ActivityLog.event_type.in_(("EMAIL_TEST_SENT", "EMAIL_TEST_FAILED")),
        )
        .order_by(ActivityLog.created_at.desc())
        .limit(10)
    ).all()
    delivery_logs = [
        AdminEmailDeliveryLogRead(
            id=event.id,
            email_type="smtp_test",
            recipient_hint=(
                event.summary.removeprefix("SMTP test email sent to ").rstrip(".")
                if event.event_type == "EMAIL_TEST_SENT"
                else event.summary.removeprefix("SMTP test email failed for ").split(" (", 1)[0]
            ),
            status="SENT" if event.event_type == "EMAIL_TEST_SENT" else "FAILED",
            summary=event.summary,
            error_code=(event.summary.rsplit("(", 1)[-1].rstrip(").") if event.event_type == "EMAIL_TEST_FAILED" and "(" in event.summary else None),
            created_at=event.created_at,
        )
        for event in events
    ]
    delivery_logs.extend(
        AdminEmailDeliveryLogRead.model_validate(entry)
        for entry in list_smtp_delivery_logs(20)
    )
    delivery_logs.sort(
        key=lambda entry: (
            entry.created_at.replace(tzinfo=timezone.utc)
            if entry.created_at.tzinfo is None
            else entry.created_at.astimezone(timezone.utc)
        ),
        reverse=True,
    )
    delivery_logs = delivery_logs[:20]
    last_event = events[0] if events else None
    return AdminEmailStatusRead(
        configured=configured,
        available=available,
        sender_email=settings.sender if settings else None,
        status="READY" if available else "UNAVAILABLE" if configured else "NOT_CONFIGURED",
        error_code=error_code,
        last_test_status=("SENT" if last_event.event_type == "EMAIL_TEST_SENT" else "FAILED") if last_event else None,
        last_test_at=last_event.created_at if last_event else None,
        delivery_logs=delivery_logs,
    )


@router.post("/email/test", response_model=AdminEmailTestRead)
def send_admin_test_email(
    request: Request,
    admin: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AdminEmailTestRead:
    """Send a rate-limited test only to the signed-in, verified Admin's mailbox."""
    limit_request(request, "admin-email-test", str(admin.id), limit=3, window_seconds=3600)
    if not admin.email or not admin.email_verified:
        raise HTTPException(status_code=403, detail="A verified Admin email address is required for this test.")
    try:
        settings = get_smtp_settings()
        send_test_email(settings, admin.email)
    except Exception as error:
        code = smtp_error_code(error)
        record_activity(
            db,
            actor_user_id=admin.id,
            event_type="EMAIL_TEST_FAILED",
            summary=f"SMTP test email failed for {mask_email_address(admin.email)} ({code}).",
            target_type="email_test",
            target_id=admin.id,
        )
        db.commit()
        raise HTTPException(
            status_code=502,
            detail="Test email delivery failed. Review the sanitized email status in Admin settings.",
        ) from None

    record_activity(
        db,
        actor_user_id=admin.id,
        event_type="EMAIL_TEST_SENT",
        summary=f"SMTP test email sent to {mask_email_address(admin.email)}.",
        target_type="email_test",
        target_id=admin.id,
    )
    db.commit()
    return AdminEmailTestRead(status="SENT", message="The test email was sent to your verified Admin address.")


@router.get("/notifications", response_model=list[NotificationRead])
def list_notifications(_: User = Depends(require_roles("MAIN_ADMIN")), db: Session = Depends(get_db)) -> list[NotificationRead]:
    rows = db.scalars(select(PlatformNotification).order_by(PlatformNotification.created_at.desc())).all()
    return [notification_response(n) for n in rows]


@router.post("/notifications", response_model=NotificationRead, status_code=201)
def create_notification(payload: NotificationCreate, admin: User = Depends(require_roles("MAIN_ADMIN")), db: Session = Depends(get_db)) -> NotificationRead:
    notice = PlatformNotification(title=payload.title.strip(), message=payload.message.strip(), created_by_id=admin.id)
    db.add(notice)
    db.flush()
    record_activity(db, actor_user_id=admin.id, event_type="NOTIFICATION_CREATED", summary=f"Platform notice #{notice.id} was created.", target_type="notification", target_id=notice.id)
    db.commit()
    db.refresh(notice)
    return notification_response(notice)


@router.patch("/notifications/{notification_id}", response_model=NotificationRead)
def update_notification(notification_id: int, payload: dict[str, bool], admin: User = Depends(require_roles("MAIN_ADMIN")), db: Session = Depends(get_db)) -> NotificationRead:
    if set(payload) != {"is_active"} or not isinstance(payload.get("is_active"), bool):
        raise HTTPException(status_code=422, detail="Only the notification active state can be changed.")
    notice = db.get(PlatformNotification, notification_id)
    if notice is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notice.is_active = payload["is_active"]
    record_activity(db, actor_user_id=admin.id, event_type="NOTIFICATION_UPDATED", summary=f"Platform notice #{notice.id} was {'activated' if notice.is_active else 'deactivated'}.", target_type="notification", target_id=notice.id)
    db.commit()
    return notification_response(notice)


@public_notifications_router.get("/active", response_model=list[NotificationRead])
def active_notifications(db: Session = Depends(get_db)) -> list[NotificationRead]:
    """Return active public notices; this endpoint never includes owner account data."""
    rows = db.scalars(select(PlatformNotification).where(PlatformNotification.is_active.is_(True)).order_by(PlatformNotification.created_at.desc())).all()
    return [notification_response(n) for n in rows]
