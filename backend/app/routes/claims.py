"""Campus member claim submission and personal claim history."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import OwnershipClaim, Report, User, current_time
from ..schemas import ClaimCreate, ClaimEvidenceResponse
from ..services.audit import record_activity
from ..services.notifications import notify_user
from .reports import can_view_report


router = APIRouter(prefix="/api/claims", tags=["ownership claims"])


@router.patch("/{claim_id}/evidence")
def submit_claim_evidence(claim_id: int, payload: ClaimEvidenceResponse, user: User = Depends(require_roles("CAMPUS_USER")), db: Session = Depends(get_db)) -> dict[str, object]:
    """Let only the claimant provide the additional information requested by Staff."""
    claim = db.get(OwnershipClaim, claim_id)
    if claim is None or claim.claimant_id != user.id:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if not claim.evidence_request:
        raise HTTPException(status_code=409, detail="Office Staff has not requested additional evidence for this claim.")
    claim.evidence_response = payload.evidence_response.strip()
    claim.status = "UNDER_REVIEW"
    claim.updated_at = current_time()
    record_activity(db, actor_user_id=user.id, event_type="CLAIM_EVIDENCE_SUBMITTED", summary=f"Additional evidence was submitted for claim #{claim.id}.", target_type="claim", target_id=claim.id)
    db.commit()
    return {"id": claim.id, "status": claim.status, "evidence_response": claim.evidence_response}


@router.post("", status_code=201)
def submit_claim(
    payload: ClaimCreate,
    user: User = Depends(require_roles("CAMPUS_USER")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Submit a short ownership claim for a Found report."""
    report = db.get(Report, payload.report_id)
    if report is None or report.type != "FOUND":
        raise HTTPException(status_code=404, detail="Found report not found.")
    # Active Found reports are claimable through the safe campus discovery view;
    # private clues and photo access remain restricted by their own APIs.
    discoverable = report.status in ("OPEN", "UNDER_REVIEW", "MATCHED")
    if not can_view_report(report, user, db) and not discoverable:
        raise HTTPException(status_code=404, detail="Found report not found.")
    if report.status in ("RETURNED", "CLOSED"):
        raise HTTPException(status_code=409, detail="This Found item is no longer accepting ownership claims.")
    if report.user_id == user.id:
        raise HTTPException(status_code=403, detail="You cannot claim a report that you submitted.")
    existing = db.scalar(
        select(OwnershipClaim).where(
            OwnershipClaim.report_id == report.id,
            OwnershipClaim.claimant_id == user.id,
            OwnershipClaim.status.in_(("PENDING", "UNDER_REVIEW")),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="You already have a claim waiting for review.")
    claim = OwnershipClaim(
        report_id=report.id,
        claimant_id=user.id,
        message=payload.message.strip(),
        ownership_details=payload.ownership_details.strip() if payload.ownership_details else None,
    )
    db.add(claim)
    report.status = "CLAIM_PENDING"
    db.flush()
    notify_user(
        db,
        report.user_id,
        title="New ownership claim",
        message="Someone submitted an ownership claim for your Found report. Lost & Found Office Staff will review it.",
        notification_type="CLAIM_SUBMITTED",
        report_id=report.id,
        claim_id=claim.id,
    )
    record_activity(
        db,
        actor_user_id=user.id,
        event_type="CLAIM_SUBMITTED",
        summary=f"An ownership claim was submitted for report #{report.id}.",
        target_type="claim",
        target_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    return {
        "id": claim.id,
        "report_id": claim.report_id,
        "status": claim.status,
        "created_at": claim.created_at,
    }


@router.get("/my")
def list_my_claims(user: User = Depends(require_roles("CAMPUS_USER")), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """Let a campus member track their own claim states."""
    claims = db.scalars(
        select(OwnershipClaim).where(OwnershipClaim.claimant_id == user.id).order_by(OwnershipClaim.created_at.desc())
    ).all()
    return [
        {
            "id": claim.id,
            "report_id": claim.report_id,
            "message": claim.message,
            "ownership_details": claim.ownership_details,
            "status": claim.status,
            "review_note": claim.review_note,
            "evidence_request": claim.evidence_request,
            "evidence_response": claim.evidence_response,
            "created_at": claim.created_at,
            "updated_at": claim.updated_at,
        }
        for claim in claims
    ]
