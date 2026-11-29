"""Operational metrics for Staff and platform-wide metrics for Admin."""

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import ItemHandover, MatchReview, OwnershipClaim, Report, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def count(db: Session, model, *conditions) -> int:
    return db.scalar(select(func.count(model.id)).where(*conditions)) or 0


def common_metrics(db: Session) -> dict:
    lost = count(db, Report, Report.type == "LOST")
    found = count(db, Report, Report.type == "FOUND")
    returned = count(db, Report, Report.type == "FOUND", Report.status == "RETURNED")
    handovers = {status: count(db, ItemHandover, ItemHandover.status == status) for status in ("SCHEDULED", "HANDED_OVER", "CANCELLED", "MISSED")}
    claims = {status: count(db, OwnershipClaim, OwnershipClaim.status == status) for status in ("PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED")}
    matches = {status: count(db, MatchReview, MatchReview.status == status) for status in ("POTENTIAL", "CONFIRMED", "DISMISSED")}
    active = count(db, Report, Report.status.in_(("OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED")))
    month_rows = db.execute(select(func.strftime("%Y-%m", Report.created_at), Report.type, Report.status, func.count(Report.id)).group_by(func.strftime("%Y-%m", Report.created_at), Report.type, Report.status).order_by(func.strftime("%Y-%m", Report.created_at))).all()
    category_rows = db.execute(select(Report.category, func.count(Report.id)).where(Report.category.is_not(None)).group_by(Report.category).order_by(func.count(Report.id).desc()).limit(10)).all()
    monthly: dict[str, dict] = {}
    for month, report_type, status, total in month_rows:
        month_key = month or "Unknown"
        counts = monthly.setdefault(month_key, {"month": month_key, "lost": 0, "found": 0, "returned": 0})
        counts[report_type.lower()] += total
        if report_type == "FOUND" and status == "RETURNED":
            counts["returned"] += total
    durations = db.execute(select(Report.created_at, ItemHandover.completed_at).join(ItemHandover, ItemHandover.report_id == Report.id).where(ItemHandover.status == "HANDED_OVER", ItemHandover.completed_at.is_not(None))).all()
    day_durations = []
    for created, completed in durations:
        if created and completed:
            start = created.replace(tzinfo=None) if created.tzinfo else created
            end = completed.replace(tzinfo=None) if completed.tzinfo else completed
            day_durations.append(max(0, (end - start).total_seconds() / 86400))
    return {
        "totals": {"lost_reports": lost, "found_reports": found, "active_reports": active, "returned_items": returned,
                   "potential_matches": matches["POTENTIAL"], "claims_pending": claims["PENDING"] + claims["UNDER_REVIEW"],
                   "claims_approved": claims["APPROVED"], "claims_rejected": claims["REJECTED"],
                   "handovers_scheduled": handovers["SCHEDULED"], "handovers_completed": handovers["HANDED_OVER"],
                   "handovers_cancelled": handovers["CANCELLED"], "handovers_missed": handovers["MISSED"]},
        "recovery_rate": round((returned / found * 100), 1) if found else 0.0,
        "average_resolution_days": round(sum(day_durations) / len(day_durations), 1) if day_durations else None,
        "reports_by_month": list(monthly.values()),
        "reports_by_category": [{"category": category or "Uncategorized", "count": total} for category, total in category_rows],
        "claims_by_status": [{"status": key, "count": value} for key, value in claims.items()],
        "matches_by_status": [{"status": key, "count": value} for key, value in matches.items()],
        "handovers_by_status": [{"status": key, "count": value} for key, value in handovers.items()],
    }


@router.get("/staff")
def staff_analytics(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> dict:
    result = common_metrics(db)
    return result


@router.get("/admin")
def admin_analytics(_: User = Depends(require_roles("MAIN_ADMIN", "SECONDARY_ADMIN")), db: Session = Depends(get_db)) -> dict:
    result = common_metrics(db)
    result["totals"].update({
        "users": count(db, User, User.role == "CAMPUS_USER"),
        "staff": count(db, User, User.role == "STAFF"),
        "admins": count(db, User, User.role.in_(("MAIN_ADMIN", "SECONDARY_ADMIN"))),
        "matches_confirmed": count(db, MatchReview, MatchReview.status == "CONFIRMED"),
    })
    return result
