"""Keep claim-driven report statuses tied to real ownership-claim records."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import OwnershipClaim, Report


def validate_report_status_change(db: Session, report: Report, status: str) -> None:
    """Prevent manual status edits from bypassing claim and handover workflows."""
    if report.status == "RETURNED" and status != "RETURNED":
        raise HTTPException(status_code=409, detail="A returned report cannot be reopened through a status edit.")
    if status == "RETURNED":
        raise HTTPException(status_code=422, detail="Only a Staff-confirmed physical handover can mark an item as returned.")
    approved_claim = db.scalar(select(OwnershipClaim.id).where(
        OwnershipClaim.report_id == report.id,
        OwnershipClaim.status == "APPROVED",
    ))
    if approved_claim is not None and status != "CLAIMED":
        raise HTTPException(status_code=409, detail="An approved claim must remain claimed until Staff records the handover.")
    active_claim = db.scalar(select(OwnershipClaim.id).where(
        OwnershipClaim.report_id == report.id,
        OwnershipClaim.status.in_(("PENDING", "UNDER_REVIEW")),
    ))
    if active_claim is not None and status not in ("CLAIM_PENDING", "UNDER_REVIEW"):
        raise HTTPException(status_code=409, detail="Resolve the active ownership claim before changing this report status.")
    if status == "CLAIM_PENDING":
        if report.type != "FOUND" or active_claim is None:
            raise HTTPException(status_code=409, detail="A Found report needs an active ownership claim before it can be marked claim pending.")
    if status == "CLAIMED":
        if report.type != "FOUND" or approved_claim is None:
            raise HTTPException(status_code=409, detail="A Found report needs an approved ownership claim before it can be marked claimed.")
