"""Operational workflows reserved for Lost & Found Office Staff."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import ActivityLog, ItemHandover, MatchReview, OwnershipClaim, Report, User, current_time
from ..schemas import ClaimRead, ClaimStatusUpdate, EvidenceRequest, HandoverConfirm, HandoverCreate, HandoverNote, HandoverRead, HandoverReschedule, HandoverScheduleCreate, PotentialMatchRead, PotentialMatchUpdate
from ..services.audit import record_activity
from ..services.notifications import notify_user
from ..services.recognition import award_finder_recognition
from ..services.ownership_verification import validate_claim_decision
from .admin import activity_response, claim_response, match_responses
from .reports import report_response

router = APIRouter(prefix="/api/staff", tags=["staff operations"])
CAMPUS_TIMEZONE = timezone(timedelta(hours=5, minutes=30))


@router.get("/dashboard")
def dashboard(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> dict[str, int]:
    """Show Office operations counts without exposing platform account controls."""
    return {
        "lost_reports": db.scalar(select(func.count(Report.id)).where(Report.type == "LOST")) or 0,
        "found_reports": db.scalar(select(func.count(Report.id)).where(Report.type == "FOUND")) or 0,
        "open_reports": db.scalar(select(func.count(Report.id)).where(Report.status == "OPEN")) or 0,
        "potential_matches": sum(item.status == "SUGGESTED" for item in match_responses(db)),
        "pending_claims": db.scalar(select(func.count(OwnershipClaim.id)).where(OwnershipClaim.status.in_(("PENDING", "UNDER_REVIEW")))) or 0,
        "returned_items": db.scalar(select(func.count(Report.id)).where(Report.status == "RETURNED")) or 0,
    }


@router.get("/matches", response_model=list[PotentialMatchRead])
def list_matches(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> list[PotentialMatchRead]:
    matches = match_responses(db, persist=True, include_review_note=True)
    db.commit()
    return matches


@router.patch("/matches/{lost_report_id}/{found_report_id}", response_model=PotentialMatchRead)
def review_match(lost_report_id: int, found_report_id: int, payload: PotentialMatchUpdate, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> PotentialMatchRead:
    status = payload.status
    lost = db.get(Report, lost_report_id)
    found = db.get(Report, found_report_id)
    if lost is None or found is None or lost.type != "LOST" or found.type != "FOUND":
        raise HTTPException(status_code=404, detail="Lost/Found report pair not found.")
    suggestions = match_responses(db, persist=True, include_review_note=True)
    suggestion = next((match for match in suggestions if match.lost_report_id == lost_report_id and match.found_report_id == found_report_id), None)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="This report pair is not a current potential match.")
    review = db.scalar(select(MatchReview).where(MatchReview.lost_report_id == lost_report_id, MatchReview.found_report_id == found_report_id))
    if review is None:
        raise HTTPException(status_code=404, detail="This report pair is not a current possible match.")
    review.status = {"SUGGESTED": "POTENTIAL", "REVIEWED": "CONFIRMED"}.get(status, status)
    review.reviewed_by_id = staff.id
    if payload.review_note is not None:
        review.review_note = payload.review_note.strip()[:300] or None
    db.flush()
    record_activity(db, actor_user_id=staff.id, event_type="MATCH_REVIEWED", summary=f"Possible-match suggestion for reports #{lost.id} and #{found.id} was marked {review.status}.", target_type="match", target_id=review.id)
    db.commit()
    updated = next((match for match in match_responses(db, include_review_note=True) if match.lost_report_id == lost_report_id and match.found_report_id == found_report_id), None)
    if updated is None:
        raise HTTPException(status_code=404, detail="This report pair is no longer an active possible match.")
    return updated


def staff_claim_rows(db: Session, claim_id: int | None = None):
    statement = select(OwnershipClaim, Report, User).join(Report, OwnershipClaim.report_id == Report.id).join(User, OwnershipClaim.claimant_id == User.id).order_by(OwnershipClaim.created_at.desc())
    if claim_id is not None:
        statement = statement.where(OwnershipClaim.id == claim_id)
    return db.execute(statement).first() if claim_id is not None else db.execute(statement).all()


@router.get("/claims", response_model=list[ClaimRead])
def list_claims(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> list[ClaimRead]:
    return [claim_response(claim, report, claimant) for claim, report, claimant in staff_claim_rows(db)]


@router.patch("/claims/{claim_id}", response_model=ClaimRead)
def update_claim(claim_id: int, payload: ClaimStatusUpdate, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> ClaimRead:
    row = staff_claim_rows(db, claim_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    claim, report, claimant = row
    checks = validate_claim_decision(db, claim, report, payload)
    prior_status = claim.status
    claim.status = payload.status
    claim.review_note = (payload.review_note or "").strip() or None
    claim.verification_checks = checks
    claim.reviewed_by_id = staff.id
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
    record_activity(db, actor_user_id=staff.id, event_type="CLAIM_REVIEWED", summary=f"Ownership claim #{claim.id} was marked {payload.status}.", target_type="claim", target_id=claim.id)
    db.commit()
    db.refresh(claim)
    return claim_response(claim, report, claimant)


@router.post("/claims/{claim_id}/request-evidence", response_model=ClaimRead)
def request_evidence(claim_id: int, payload: EvidenceRequest, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> ClaimRead:
    request = payload.request.strip()
    row = staff_claim_rows(db, claim_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    claim, report, claimant = row
    if claim.status not in ("PENDING", "UNDER_REVIEW"):
        raise HTTPException(status_code=409, detail="Additional information can only be requested for an active claim.")
    claim.evidence_request = request
    claim.status = "UNDER_REVIEW"
    claim.reviewed_by_id = staff.id
    claim.updated_at = current_time()
    notify_user(db, claimant.id, title="Additional information requested", message=f"Lost & Found Office Staff requested more information about your claim for {report.item_name}.", notification_type="CLAIM_EVIDENCE_REQUESTED", report_id=report.id, claim_id=claim.id)
    record_activity(db, actor_user_id=staff.id, event_type="CLAIM_EVIDENCE_REQUESTED", summary=f"Additional evidence was requested for claim #{claim.id}.", target_type="claim", target_id=claim.id)
    db.commit()
    return claim_response(claim, report, claimant)


def handover_response(db: Session, handover: ItemHandover) -> HandoverRead:
    report = db.get(Report, handover.report_id)
    claimant = db.get(User, handover.claimant_id) if handover.claimant_id else None
    staff_user = db.get(User, handover.staff_user_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Handover report not found.")
    return HandoverRead(
        id=handover.id,
        handover_reference=handover.handover_reference,
        claim_id=handover.claim_id,
        report_id=report.id,
        item_name=report.item_name,
        claimant_id=handover.claimant_id,
        claimant_name=claimant.name if claimant else handover.recipient_name,
        staff_id=handover.staff_user_id,
        staff_name=staff_user.name if staff_user else None,
        recipient_name=handover.recipient_name,
        scheduled_date=handover.scheduled_date,
        scheduled_time=handover.scheduled_time,
        location=handover.location,
        status=handover.status,
        internal_notes=handover.notes,
        identity_checked=handover.identity_checked,
        created_at=handover.created_at,
        updated_at=handover.updated_at,
        completed_at=handover.completed_at,
    )


def validate_collection_time(scheduled_date, scheduled_time) -> None:
    campus_now = datetime.now(CAMPUS_TIMEZONE)
    scheduled_at = datetime.combine(scheduled_date, scheduled_time, tzinfo=CAMPUS_TIMEZONE)
    if scheduled_at <= campus_now:
        raise HTTPException(status_code=422, detail="Choose a future collection date and time in Bennett University local time.")


def append_handover_note(handover: ItemHandover, note: str | None) -> None:
    note = (note or "").strip()
    if note:
        handover.notes = f"{handover.notes}\n{note}".strip() if handover.notes else note


def complete_handover(db: Session, handover: ItemHandover, staff: User, *, identity_checked: bool, note: str | None = None) -> HandoverRead:
    if handover.status != "SCHEDULED":
        raise HTTPException(status_code=409, detail="Only a scheduled collection can be confirmed.")
    if not identity_checked:
        raise HTTPException(status_code=422, detail="Confirm the recipient's identity before recording handover.")
    report = db.get(Report, handover.report_id)
    if report is None or report.type != "FOUND":
        raise HTTPException(status_code=404, detail="Found report not found.")
    if report.status == "RETURNED":
        raise HTTPException(status_code=409, detail="This item has already been returned.")
    if report.status != "CLAIMED":
        raise HTTPException(status_code=409, detail="The report must have an approved ownership claim before handover.")
    now = current_time()
    handover.status = "HANDED_OVER"
    handover.identity_checked = True
    handover.completed_at = now
    handover.updated_at = now
    handover.staff_user_id = staff.id
    append_handover_note(handover, note)
    report.status = "RETURNED"
    db.flush()
    if handover.claimant_id is not None:
        notify_user(db, handover.claimant_id, title="Item successfully returned", message=f"Your collection for {report.item_name} was confirmed by Lost & Found Office Staff. The report is now marked returned.", notification_type="ITEM_RETURNED", report_id=report.id, claim_id=handover.claim_id, handover_id=handover.id)
    if report.user_id is not None:
        notify_user(db, report.user_id, title="Your found item was returned", message="An item from one of your Found reports was successfully handed back to its owner.", notification_type="ITEM_RETURNED", report_id=report.id, claim_id=handover.claim_id, handover_id=handover.id)
    for badge_key in award_finder_recognition(db, report, handover):
        title = "Helpful Finder" if badge_key == "HELPFUL_FINDER" else "Campus Contributor"
        if report.user_id is not None:
            notify_user(db, report.user_id, title=f"Recognition earned: {title}", message="A verified return earned you a Retrieve recognition badge. View it from your campus dashboard.", notification_type="RECOGNITION_AWARDED", report_id=report.id, handover_id=handover.id)
    record_activity(db, actor_user_id=staff.id, event_type="ITEM_HANDED_OVER", summary=f"Handover {handover.handover_reference or handover.id} for Found report #{report.id} was confirmed.", target_type="handover", target_id=handover.id)
    db.commit()
    db.refresh(handover)
    return handover_response(db, handover)


@router.get("/handovers", response_model=list[HandoverRead])
def list_handovers(
    status: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    _: User = Depends(require_roles("STAFF")),
    db: Session = Depends(get_db),
) -> list[HandoverRead]:
    if status and status not in {"PENDING_HANDOVER", "SCHEDULED", "HANDED_OVER", "RETURNED", "CANCELLED", "MISSED"}:
        raise HTTPException(status_code=422, detail="Choose a valid handover status.")
    statement = select(ItemHandover).order_by(ItemHandover.scheduled_date.desc(), ItemHandover.scheduled_time.desc(), ItemHandover.created_at.desc())
    if status:
        statement = statement.where(ItemHandover.status == status)
    if start_date:
        statement = statement.where(ItemHandover.scheduled_date >= start_date)
    if end_date:
        statement = statement.where(ItemHandover.scheduled_date <= end_date)
    return [handover_response(db, row) for row in db.scalars(statement).all()]


@router.get("/handovers/{handover_id}", response_model=HandoverRead)
def get_handover(handover_id: int, _: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    handover = db.get(ItemHandover, handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found.")
    return handover_response(db, handover)


@router.post("/handovers", response_model=HandoverRead, status_code=201)
def create_handover(payload: HandoverScheduleCreate, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    validate_collection_time(payload.scheduled_date, payload.scheduled_time)
    claim = db.get(OwnershipClaim, payload.claim_id)
    if claim is None or claim.status != "APPROVED":
        raise HTTPException(status_code=422, detail="Only an approved ownership claim can be scheduled.")
    report = db.get(Report, claim.report_id)
    claimant = db.get(User, claim.claimant_id)
    if report is None or report.type != "FOUND" or claimant is None:
        raise HTTPException(status_code=404, detail="Approved Found claim not found.")
    previous = db.scalar(select(ItemHandover).where(ItemHandover.claim_id == claim.id).order_by(ItemHandover.created_at.desc()))
    if previous and previous.status not in ("CANCELLED", "MISSED"):
        raise HTTPException(status_code=409, detail="This claim already has an active or completed handover record. Reschedule the existing record instead.")
    now = current_time()
    if previous:
        handover = previous
        handover.staff_user_id = staff.id
        handover.scheduled_date = payload.scheduled_date
        handover.scheduled_time = payload.scheduled_time
        handover.location = payload.location.strip()
        handover.status = "SCHEDULED"
        handover.completed_at = None
        handover.identity_checked = False
        append_handover_note(handover, payload.internal_notes)
        handover.updated_at = now
        event_type = "HANDOVER_RESCHEDULED"
        title = "Collection rescheduled"
        message = f"The collection for {report.item_name} is now scheduled for {payload.scheduled_date.isoformat()} at {payload.scheduled_time.strftime('%H:%M')} at {payload.location.strip()}."
    else:
        handover = ItemHandover(
            handover_reference=f"FND-{uuid4().hex[:10].upper()}",
            report_id=report.id,
            claim_id=claim.id,
            claimant_id=claimant.id,
            staff_user_id=staff.id,
            recipient_name=claimant.name,
            scheduled_date=payload.scheduled_date,
            scheduled_time=payload.scheduled_time,
            location=payload.location.strip(),
            status="SCHEDULED",
            notes=(payload.internal_notes or "").strip() or None,
        )
        db.add(handover)
        db.flush()
        event_type = "HANDOVER_SCHEDULED"
        title = "Item collection scheduled"
        message = f"Collection for {report.item_name} is scheduled for {payload.scheduled_date.isoformat()} at {payload.scheduled_time.strftime('%H:%M')} at {payload.location.strip()}."
    db.flush()
    notify_user(db, claimant.id, title=title, message=message, notification_type=event_type, report_id=report.id, claim_id=claim.id, handover_id=handover.id)
    record_activity(db, actor_user_id=staff.id, event_type=event_type, summary=f"Handover {handover.handover_reference} for Found report #{report.id} was scheduled.", target_type="handover", target_id=handover.id)
    db.commit()
    db.refresh(handover)
    return handover_response(db, handover)


@router.patch("/handovers/{handover_id}", response_model=HandoverRead)
def reschedule_handover(handover_id: int, payload: HandoverReschedule, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    validate_collection_time(payload.scheduled_date, payload.scheduled_time)
    handover = db.get(ItemHandover, handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found.")
    if handover.status not in ("SCHEDULED", "CANCELLED", "MISSED"):
        raise HTTPException(status_code=409, detail="Only a scheduled, cancelled, or missed collection can be rescheduled.")
    claim = db.get(OwnershipClaim, handover.claim_id) if handover.claim_id else None
    report = db.get(Report, handover.report_id)
    if claim is None or claim.status != "APPROVED" or report is None or report.status != "CLAIMED":
        raise HTTPException(status_code=409, detail="The approved claim must remain active before rescheduling collection.")
    previous_status = handover.status
    handover.scheduled_date = payload.scheduled_date
    handover.scheduled_time = payload.scheduled_time
    handover.location = payload.location.strip()
    handover.status = "SCHEDULED"
    handover.completed_at = None
    handover.identity_checked = False
    handover.staff_user_id = staff.id
    handover.updated_at = current_time()
    append_handover_note(handover, payload.internal_notes)
    notify_user(db, handover.claimant_id, title="Collection rescheduled", message=f"Your collection is now scheduled for {payload.scheduled_date.isoformat()} at {payload.scheduled_time.strftime('%H:%M')} at {payload.location.strip()}.", notification_type="HANDOVER_RESCHEDULED", report_id=handover.report_id, claim_id=handover.claim_id, handover_id=handover.id)
    record_activity(db, actor_user_id=staff.id, event_type="HANDOVER_RESCHEDULED", summary=f"Handover {handover.handover_reference or handover.id} was rescheduled from {previous_status} for report #{handover.report_id}.", target_type="handover", target_id=handover.id)
    db.commit()
    db.refresh(handover)
    return handover_response(db, handover)


@router.post("/handovers/{handover_id}/confirm", response_model=HandoverRead)
def confirm_handover(handover_id: int, payload: HandoverConfirm, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    handover = db.get(ItemHandover, handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found.")
    return complete_handover(db, handover, staff, identity_checked=payload.recipient_identity_checked, note=payload.internal_notes)


@router.post("/handovers/{handover_id}/cancel", response_model=HandoverRead)
def cancel_handover(handover_id: int, payload: HandoverNote, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    handover = db.get(ItemHandover, handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found.")
    if handover.status != "SCHEDULED":
        raise HTTPException(status_code=409, detail="Only a scheduled collection can be cancelled.")
    handover.status = "CANCELLED"
    handover.updated_at = current_time()
    append_handover_note(handover, payload.internal_notes)
    report = db.get(Report, handover.report_id)
    notify_user(db, handover.claimant_id, title="Collection cancelled", message=f"The scheduled collection for {report.item_name if report else 'your item'} was cancelled. Contact the Lost & Found Office to arrange another time.", notification_type="HANDOVER_CANCELLED", report_id=handover.report_id, claim_id=handover.claim_id, handover_id=handover.id)
    record_activity(db, actor_user_id=staff.id, event_type="HANDOVER_CANCELLED", summary=f"Handover {handover.handover_reference or handover.id} was cancelled.", target_type="handover", target_id=handover.id)
    db.commit()
    db.refresh(handover)
    return handover_response(db, handover)


@router.post("/handovers/{handover_id}/mark-missed", response_model=HandoverRead)
def mark_handover_missed(handover_id: int, payload: HandoverNote, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> HandoverRead:
    handover = db.get(ItemHandover, handover_id)
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found.")
    if handover.status != "SCHEDULED":
        raise HTTPException(status_code=409, detail="Only a scheduled collection can be marked missed.")
    if handover.scheduled_date and handover.scheduled_time:
        scheduled_at = datetime.combine(handover.scheduled_date, handover.scheduled_time, tzinfo=CAMPUS_TIMEZONE)
        if scheduled_at > datetime.now(CAMPUS_TIMEZONE):
            raise HTTPException(status_code=409, detail="A future collection cannot be marked missed.")
    handover.status = "MISSED"
    handover.updated_at = current_time()
    append_handover_note(handover, payload.internal_notes)
    report = db.get(Report, handover.report_id)
    notify_user(db, handover.claimant_id, title="Collection marked missed", message=f"The collection for {report.item_name if report else 'your item'} was marked missed. Contact the Lost & Found Office if you still need to collect it.", notification_type="HANDOVER_MISSED", report_id=handover.report_id, claim_id=handover.claim_id, handover_id=handover.id)
    record_activity(db, actor_user_id=staff.id, event_type="HANDOVER_MISSED", summary=f"Handover {handover.handover_reference or handover.id} was marked missed.", target_type="handover", target_id=handover.id)
    db.commit()
    db.refresh(handover)
    return handover_response(db, handover)


@router.get("/items")
def list_items(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """Keep the existing list of claimed and returned items available."""
    reports = db.scalars(select(Report).where(Report.type == "FOUND", Report.status.in_(("CLAIMED", "RETURNED"))).order_by(Report.updated_at.desc())).all()
    return [report_response(report).model_dump(mode="json") for report in reports]


@router.post("/items/handover", status_code=201)
def record_handover(payload: HandoverCreate, staff: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> dict[str, object]:
    """Compatibility endpoint for the existing immediate-confirmation workflow."""
    report = db.get(Report, payload.report_id)
    claim = db.get(OwnershipClaim, payload.claim_id)
    if report is None or report.type != "FOUND":
        raise HTTPException(status_code=404, detail="Found report not found.")
    if claim is None or claim.report_id != report.id or claim.status != "APPROVED":
        raise HTTPException(status_code=422, detail="Handover requires an approved claim for this report.")
    if not payload.recipient_identity_checked:
        raise HTTPException(status_code=422, detail="Confirm the recipient's identity before recording handover.")
    claimant = db.get(User, claim.claimant_id)
    if claimant is None or payload.recipient_name.strip().casefold() != claimant.name.strip().casefold():
        raise HTTPException(status_code=422, detail="The recipient name must match the approved claimant's account name.")
    previous = db.scalar(select(ItemHandover).where(ItemHandover.claim_id == claim.id))
    if previous and previous.status == "HANDED_OVER":
        raise HTTPException(status_code=409, detail="This claim has already been handed over.")
    if previous:
        handover = previous
        handover.status = "SCHEDULED"
        handover.recipient_name = claimant.name
        handover.staff_user_id = staff.id
        handover.claimant_id = claimant.id
        handover.identity_checked = False
        handover.updated_at = current_time()
    else:
        handover = ItemHandover(handover_reference=f"FND-{uuid4().hex[:10].upper()}", report_id=report.id, claim_id=claim.id, claimant_id=claimant.id, staff_user_id=staff.id, recipient_name=claimant.name, status="SCHEDULED")
        db.add(handover)
        db.flush()
    response = complete_handover(db, handover, staff, identity_checked=True, note=payload.notes)
    return {"id": response.id, "report_id": response.report_id, "recipient_name": response.recipient_name, "notes": response.internal_notes, "created_at": response.created_at.isoformat()}


@router.get("/activity")
def list_activity(_: User = Depends(require_roles("STAFF")), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    allowed = ("REPORT_STATUS_CHANGED", "MATCH_REVIEWED", "CLAIM_REVIEWED", "CLAIM_EVIDENCE_REQUESTED", "CLAIM_EVIDENCE_SUBMITTED", "HANDOVER_SCHEDULED", "HANDOVER_RESCHEDULED", "HANDOVER_CANCELLED", "HANDOVER_MISSED", "ITEM_HANDED_OVER")
    rows = db.scalars(select(ActivityLog).where(ActivityLog.event_type.in_(allowed)).order_by(ActivityLog.created_at.desc()).limit(200)).all()
    return [activity_response(db, row).model_dump(mode="json") for row in rows]
