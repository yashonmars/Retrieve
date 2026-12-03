"""Operational metrics for Staff and platform-wide metrics for Admin."""

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.sql.functions import count as sql_count
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import ItemHandover, MatchReview, OwnershipClaim, Report, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def count(db: Session, model, *conditions) -> int:
    """Return the number of model rows matching the supplied conditions."""
    return db.scalar(select(sql_count(model.id)).where(*conditions)) or 0


def status_counts(db: Session, model, statuses: tuple[str, ...]) -> dict:
    """Count rows in a model grouped by the supplied statuses."""
    return {status: count(db, model, model.status == status) for status in statuses}


def monthly_metrics(db: Session) -> list:
    """Build monthly report and completed-handover metrics."""
    month_rows = db.execute(select(
        func.strftime("%Y-%m", Report.created_at), Report.type,
        sql_count(Report.id),
    ).group_by(func.strftime("%Y-%m", Report.created_at), Report.type)
     .order_by(func.strftime("%Y-%m", Report.created_at))).all()
    handover_rows = db.execute(select(
        func.strftime("%Y-%m", ItemHandover.completed_at),
        sql_count(ItemHandover.report_id.distinct()),
    ).where(ItemHandover.status == "HANDED_OVER", ItemHandover.completed_at.is_not(None))
     .group_by(func.strftime("%Y-%m", ItemHandover.completed_at))).all()

    monthly: dict[str, dict] = {}
    for month, report_type, total in month_rows:
        month_key = month or "Unknown"
        counts = monthly.setdefault(month_key, {"month": month_key, "lost": 0, "found": 0, "returned": 0})
        if report_type.lower() in ("lost", "found"):
            counts[report_type.lower()] += total
    for month, completed_count in handover_rows:
        month_key = month or "Unknown"
        counts = monthly.setdefault(month_key, {"month": month_key, "lost": 0, "found": 0, "returned": 0})
        counts["returned"] = completed_count
    return list(monthly.values())


def category_metrics(db: Session) -> tuple[list, list]:
    """Build category totals and found-item recovery metrics."""
    category_rows = db.execute(select(Report.category, sql_count(Report.id)).where(
        Report.category.is_not(None)
    ).group_by(Report.category).order_by(sql_count(Report.id).desc()).limit(10)).all()
    recovery_rows = db.execute(select(
        Report.category,
        sql_count(Report.id),
        func.sum(case((Report.status == "RETURNED", 1), else_=0)),
    ).where(Report.type == "FOUND").group_by(Report.category)
     .order_by(sql_count(Report.id).desc()).limit(10)).all()

    totals = [{"category": category or "Uncategorized", "count": total} for category, total in category_rows]
    recovery = [{
        "category": category or "Uncategorized",
        "found": total,
        "returned": recovered or 0,
        "recovery_rate": round(((recovered or 0) / total * 100), 1) if total else 0.0,
    } for category, total, recovered in recovery_rows]
    return totals, recovery


def average_resolution_days(db: Session) -> float | None:
    """Calculate average completed-handover resolution time in days."""
    durations = db.execute(select(Report.created_at, ItemHandover.completed_at).join(
        ItemHandover, ItemHandover.report_id == Report.id
    ).where(ItemHandover.status == "HANDED_OVER", ItemHandover.completed_at.is_not(None))).all()
    day_durations = []
    for created, completed in durations:
        if created and completed:
            start = created.replace(tzinfo=None) if created.tzinfo else created
            end = completed.replace(tzinfo=None) if completed.tzinfo else completed
            day_durations.append(max(0, (end - start).total_seconds() / 86400))
    return round(sum(day_durations) / len(day_durations), 1) if day_durations else None


def common_metrics(db: Session) -> dict:
    """Return operational metrics shared by staff and administrator views."""
    lost = count(db, Report, Report.type == "LOST")
    found = count(db, Report, Report.type == "FOUND")
    returned = count(db, Report, Report.type == "FOUND", Report.status == "RETURNED")
    handovers = status_counts(db, ItemHandover, ("SCHEDULED", "HANDED_OVER", "CANCELLED", "MISSED"))
    claims = status_counts(db, OwnershipClaim, ("PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED"))
    matches = status_counts(db, MatchReview, ("POTENTIAL", "CONFIRMED", "DISMISSED"))
    active = count(db, Report, Report.status.in_(("OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED")))
    category_totals, category_recovery = category_metrics(db)
    return {
        "totals": {"lost_reports": lost, "found_reports": found, "active_reports": active, "returned_items": returned,
                   "pending_recoveries": count(db, Report, Report.type == "FOUND", Report.status.in_(("MATCHED", "CLAIM_PENDING", "CLAIMED"))),
                   "potential_matches": matches["POTENTIAL"], "claims_pending": claims["PENDING"] + claims["UNDER_REVIEW"],
                   "claims_approved": claims["APPROVED"], "claims_rejected": claims["REJECTED"],
                   "handovers_scheduled": handovers["SCHEDULED"], "handovers_completed": handovers["HANDED_OVER"],
                   "handovers_cancelled": handovers["CANCELLED"], "handovers_missed": handovers["MISSED"]},
        "recovery_rate": round((returned / found * 100), 1) if found else 0.0,
        "average_resolution_days": average_resolution_days(db),
        "reports_by_month": monthly_metrics(db),
        "reports_by_category": category_totals,
        "category_recovery": category_recovery,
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
