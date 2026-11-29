"""Optional badges earned from verified Staff-confirmed returns."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ItemHandover, Report, UserRecognition


BADGES = {
    "HELPFUL_FINDER": (
        "Helpful Finder",
        "A Found report you submitted was successfully handed back to its owner.",
    ),
    "CAMPUS_CONTRIBUTOR": (
        "Campus Contributor",
        "Three Found reports you submitted were successfully handed back to their owners.",
    ),
}


def award_finder_recognition(db: Session, report: Report, handover: ItemHandover) -> list[str]:
    """Award each eligible badge once, only after Staff confirms a return."""
    finder_id = report.user_id
    if finder_id is None or report.type != "FOUND" or handover.status != "HANDED_OVER":
        return []
    completed_returns = db.scalar(
        select(func.count(ItemHandover.id))
        .join(Report, Report.id == ItemHandover.report_id)
        .where(
            Report.user_id == finder_id,
            Report.type == "FOUND",
            ItemHandover.status == "HANDED_OVER",
        )
    ) or 0
    eligible = ["HELPFUL_FINDER"]
    if completed_returns >= 3:
        eligible.append("CAMPUS_CONTRIBUTOR")
    awarded: list[str] = []
    for badge_key in eligible:
        exists = db.scalar(
            select(UserRecognition.id).where(
                UserRecognition.user_id == finder_id,
                UserRecognition.badge_key == badge_key,
            )
        )
        if exists is None:
            db.add(
                UserRecognition(
                    user_id=finder_id,
                    badge_key=badge_key,
                    source_handover_id=handover.id,
                )
            )
            awarded.append(badge_key)
    return awarded
