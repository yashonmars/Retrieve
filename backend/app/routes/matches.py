"""Authenticated, explainable Lost-to-Found possible-match endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Report, User
from ..schemas import PotentialMatchRead
from ..services.audit import record_activity
from ..services.notifications import notify_user
from ..models import MatchReview
from ..services.report_matching import match_responses
from .reports import can_view_report

router = APIRouter(prefix="/api/reports", tags=["possible report matches"])


def _accessible_report(report_id: int, user: User, db: Session) -> Report:
    report = db.get(Report, report_id)
    if report is None or not can_view_report(report, user, db):
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@router.get("/{report_id}/matches", response_model=list[PotentialMatchRead])
def get_report_matches(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PotentialMatchRead]:
    """Calculate current candidates for this report without a whole-platform scan."""
    report = _accessible_report(report_id, user, db)
    return match_responses(db, report_id=report.id, include_dismissed=user.role != "CAMPUS_USER")


@router.post("/{report_id}/generate-matches", response_model=list[PotentialMatchRead])
def generate_report_matches(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PotentialMatchRead]:
    """Refresh and save ranked pairs for one report, updating existing pairs in place."""
    report = _accessible_report(report_id, user, db)
    existing = set(db.scalars(select(MatchReview.id).where(
        MatchReview.lost_report_id == (report.id if report.type == "LOST" else -1)
        if report.type == "LOST" else MatchReview.found_report_id == report.id
    )).all())
    matches = match_responses(
        db,
        report_id=report.id,
        persist=True,
        include_dismissed=user.role != "CAMPUS_USER",
    )
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="MATCHES_GENERATED",
        summary=f"Possible matches were refreshed for report #{report.id}.",
        target_type="report",
        target_id=report.id,
    )
    # Notify owners only for candidate pairs that were just created. Message text
    # deliberately avoids disclosing another reporter's identity or contact data.
    for match in matches:
        pair = db.scalar(select(MatchReview).where(
            MatchReview.lost_report_id == match.lost_report_id,
            MatchReview.found_report_id == match.found_report_id,
        ))
        if pair and pair.id not in existing:
            lost_report = db.get(Report, match.lost_report_id)
            found_report = db.get(Report, match.found_report_id)
            for owner_id, own_report in ((lost_report.user_id, lost_report), (found_report.user_id, found_report)):
                if owner_id is not None and owner_id != user.id:
                    notify_user(db, owner_id, title="A possible item match was found", message=f"Retrieve found a possible match for your {own_report.type.lower()} report, {own_report.item_name}. Review it from your dashboard.", notification_type="POSSIBLE_MATCH", report_id=own_report.id)
    db.commit()
    return matches
