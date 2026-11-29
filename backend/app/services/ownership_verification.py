"""Human review rules for ownership claims. Possible-match scores are never proof."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import OwnershipClaim, Report
from ..schemas import ClaimStatusUpdate


def validate_claim_decision(
    db: Session, claim: OwnershipClaim, report: Report, payload: ClaimStatusUpdate
) -> list[str]:
    """Require recorded human checks and claimant-provided clues before approval."""
    checks = list(dict.fromkeys(payload.verification_checks))
    if claim.status in ("APPROVED", "REJECTED") and payload.status != claim.status:
        raise HTTPException(status_code=409, detail="A decided claim cannot be reopened from this review screen.")
    if payload.status in ("APPROVED", "REJECTED") and claim.status not in ("PENDING", "UNDER_REVIEW", payload.status):
        raise HTTPException(status_code=409, detail="Only an active claim can receive a new decision.")
    if payload.status == "APPROVED":
        if report.type != "FOUND":
            raise HTTPException(status_code=409, detail="Only a Found item can have an approved ownership claim.")
        if report.status in ("RETURNED", "CLOSED"):
            raise HTTPException(status_code=409, detail="This item is no longer available for an ownership decision.")
        if not (claim.ownership_details or claim.evidence_response):
            raise HTTPException(status_code=409, detail="Ask the claimant for item-specific ownership details before approval.")
        if "ITEM_SPECIFIC_DETAILS_MATCH" not in checks:
            raise HTTPException(status_code=422, detail="Confirm that the item-specific details match before approval.")
        if not ({"SUPPORTING_EVIDENCE_REVIEWED", "IN_PERSON_CHECK_COMPLETED"} & set(checks)):
            raise HTTPException(status_code=422, detail="Review supporting evidence or complete an in-person check before approval.")
        if len((payload.review_note or "").strip()) < 10:
            raise HTTPException(status_code=422, detail="Add a review note of at least 10 characters before approval.")
        another_approved_claim = db.scalar(
            select(OwnershipClaim.id).where(
                OwnershipClaim.report_id == report.id,
                OwnershipClaim.id != claim.id,
                OwnershipClaim.status == "APPROVED",
            )
        )
        if another_approved_claim:
            raise HTTPException(status_code=409, detail="Another claim has already been approved for this item.")
    elif payload.status == "REJECTED" and len((payload.review_note or "").strip()) < 10:
        raise HTTPException(status_code=422, detail="Add a review note of at least 10 characters before rejecting a claim.")
    return checks
