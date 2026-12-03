"""Authenticated public-to-campus discovery of active reports."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import Report, User
from ..schemas import ReportType

router = APIRouter(prefix="/api/archive", tags=["campus item discovery"])
DISCOVERABLE_STATUSES = ("OPEN", "UNDER_REVIEW", "MATCHED")


def safe_archive_item(row: Report) -> dict[str, object]:
    """Build the limited report projection exposed to signed-in campus users."""
    return {
        "id": row.id, "type": row.type, "item_name": row.item_name, "category": row.category,
        "color": row.color, "campus_area": row.campus_landmark or "Bennett University campus",
        "date": row.date_time.date().isoformat() if row.date_time else None, "status": row.status,
    }


@router.get("/reports")
# Query parameters are intentionally explicit so FastAPI can validate and document them.
# pylint: disable=too-many-arguments,too-many-positional-arguments
def discover_reports(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    report_type: ReportType | None = Query(default=None, alias="type"),
    category: str | None = Query(default=None, max_length=80),
    location: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Search only active reports and return general, privacy-safe item details."""
    statement = select(Report).where(Report.status.in_(DISCOVERABLE_STATUSES))
    if report_type:
        statement = statement.where(Report.type == report_type)
    if category:
        statement = statement.where(Report.category.ilike(f"%{category.strip()}%"))
    if location:
        statement = statement.where(Report.campus_landmark.ilike(f"%{location.strip()}%"))
    if q:
        term = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Report.item_name.ilike(term),
                Report.category.ilike(term),
                Report.color.ilike(term),
                Report.campus_landmark.ilike(term),
            )
        )
    if date_from:
        statement = statement.where(func.date(Report.date_time) >= date_from.isoformat())
    if date_to:
        statement = statement.where(func.date(Report.date_time) <= date_to.isoformat())
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(Report.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [safe_archive_item(row) for row in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/reports/{report_id}")
def read_discoverable_report(
    report_id: int,
    _: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return one active report using the same privacy-safe projection as search."""
    row = db.get(Report, report_id)
    if row is None or row.status not in DISCOVERABLE_STATUSES:
        raise HTTPException(status_code=404, detail="Active report not found.")
    return safe_archive_item(row)
