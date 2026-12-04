"""Explainable local scoring for possible Lost and Found report pairs."""

from datetime import datetime, timezone
from difflib import SequenceMatcher
from math import asin, cos, radians, sin, sqrt
import re
from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MatchReview, Report, current_time
from ..schemas import MatchReportPreview, PotentialMatchRead, ReportStatus

ACTIVE_STATUSES = ("OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED")
MAX_REPORTS_PER_TYPE = 250
MIN_MATCH_SCORE = 25
MATCHING_METHOD = "weighted_structured_text_gps_v2"
WEIGHTS = {
    "item": 22,
    "category": 15,
    "brand": 12,
    "color": 10,
    "model": 8,
    "description": 18,
    "visible_details": 2,
    "location": 8,
    "date": 5,
}
WORD_ALIASES = {
    "backpack": "bag", "backpacks": "bag", "rucksack": "bag", "rucksacks": "bag",
    "macbook": "laptop", "macbooks": "laptop", "notebookcomputer": "laptop",
    "smartphone": "phone", "cellphone": "phone", "mobile": "phone", "mobiles": "phone",
    "earbuds": "earbud", "headphones": "headphone", "spectacles": "glasses", "eyeglasses": "glasses",
    "compartment": "section", "compartments": "section", "attached": "with",
}
COLOR_WORDS = {
    "black", "white", "silver", "red", "blue", "green", "yellow", "brown",
    "grey", "gray", "gold", "pink", "purple", "orange",
}


def normalize(value: str | None) -> str:
    """Make free-text values comparable without changing their meaning."""
    if not value:
        return ""
    words = re.findall(r"[a-z0-9]+", value.casefold())
    return " ".join(WORD_ALIASES[word] if word in WORD_ALIASES else word for word in words)


def text_similarity(first: str | None, second: str | None) -> float:
    """Return a simple overlap score for words and phrasing, not semantic AI."""
    left, right = normalize(first), normalize(second)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    left_words, right_words = set(left.split()), set(right.split())
    overlap = 2 * len(left_words & right_words) / max(1, len(left_words) + len(right_words))
    phrase = SequenceMatcher(None, left, right).ratio()
    return min(1.0, max(overlap, phrase * 0.82))


def item_name_similarity(first: str | None, second: str | None) -> float:
    """Compare object names without letting a shared color count twice."""
    first_words = [word for word in normalize(first).split() if word not in COLOR_WORDS]
    second_words = [word for word in normalize(second).split() if word not in COLOR_WORDS]
    return text_similarity(" ".join(first_words), " ".join(second_words))


def date_similarity(lost_date: datetime | None, found_date: datetime | None) -> float:
    """Use date/time only as a supporting signal, never as a hard filter."""
    if lost_date is None or found_date is None:
        return 0.0
    left = lost_date.replace(tzinfo=timezone.utc) if lost_date.tzinfo is None else lost_date
    right = found_date.replace(tzinfo=timezone.utc) if found_date.tzinfo is None else found_date
    days = abs((left - right).total_seconds()) / 86400
    if days <= 1:
        return 1.0
    if days <= 3:
        return 0.75
    if days <= 7:
        return 0.45
    if days <= 14:
        return 0.2
    return 0.0


def gps_distance_km(first: Report, second: Report) -> float | None:
    """Return a coarse distance only when both device fixes have useful accuracy."""
    if (
        first.latitude is None
        or first.longitude is None
        or second.latitude is None
        or second.longitude is None
    ):
        return None
    if first.location_source != "DEVICE" or second.location_source != "DEVICE":
        return None
    if (first.location_accuracy_m or 0) > 1000 or (second.location_accuracy_m or 0) > 1000:
        return None
    latitude1 = float(first.latitude)
    longitude1 = float(first.longitude)
    latitude2 = float(second.latitude)
    longitude2 = float(second.longitude)
    delta_latitude = radians(latitude2 - latitude1)
    delta_longitude = radians(longitude2 - longitude1)
    part = sin(delta_latitude / 2) ** 2 + cos(radians(latitude1)) * cos(radians(latitude2)) * sin(delta_longitude / 2) ** 2
    return 6371 * 2 * asin(sqrt(min(1.0, part)))


def _ai_value(found: Report, name: str) -> tuple[str | None, float]:
    analysis = found.ai_analysis
    if analysis is None or analysis.analysis_status != "COMPLETED":
        return None, 0.0
    attributes = {
        "item": (analysis.item_type, "item_type"),
        "category": (analysis.category, "category"),
        "brand": (analysis.brand, "brand"),
        "color": (analysis.color, "color"),
        "model": (analysis.model, "model"),
        "description": (analysis.visual_description, "visual_description"),
    }
    value, confidence_key = attributes[name]
    score = (analysis.field_confidence or {}).get(confidence_key, 0.0)
    if not value or score < 0.35:
        return None, 0.0
    return value, float(score)


def _pair_signals(lost: Report, found: Report) -> tuple[dict[str, float], dict[str, str]]:
    ai_item, item_confidence = _ai_value(found, "item")
    ai_category, category_confidence = _ai_value(found, "category")
    ai_brand, brand_confidence = _ai_value(found, "brand")
    ai_color, color_confidence = _ai_value(found, "color")
    ai_model, model_confidence = _ai_value(found, "model")
    ai_description, description_confidence = _ai_value(found, "description")

    item_score = max(
        item_name_similarity(lost.item_name, found.item_name),
        item_name_similarity(lost.item_name, ai_item) * item_confidence,
    )
    category_score = max(
        text_similarity(lost.category, found.category),
        text_similarity(lost.category, ai_category) * category_confidence,
    )
    brand_score = max(
        text_similarity(lost.brand, found.brand),
        text_similarity(lost.brand, ai_brand) * brand_confidence,
    )
    color_score = max(
        text_similarity(lost.color, found.color),
        text_similarity(lost.color, ai_color) * color_confidence,
    )
    model_score = max(
        text_similarity(lost.model, found.model),
        text_similarity(lost.model, ai_model) * model_confidence,
    )
    manual_description_score = text_similarity(lost.description, found.description)
    visual_description_score = text_similarity(lost.description, ai_description) * description_confidence
    description_score = max(manual_description_score, visual_description_score)

    analysis = found.ai_analysis
    visual_details = " ".join(
        (analysis.visible_text or []) + (analysis.distinctive_features or [])
        if analysis and analysis.analysis_status == "COMPLETED"
        else []
    )
    visible_score = text_similarity(lost.description, visual_details)
    location_score = text_similarity(lost.location, found.location)
    time_score = date_similarity(lost.date_time, found.date_time)
    distance = gps_distance_km(lost, found)
    gps_score = 0.0 if distance is None or distance > 2 else 1.0 if distance <= 0.15 else 0.7 if distance <= 0.5 else 0.35

    signals = {
        "item": item_score,
        "category": category_score,
        "brand": brand_score,
        "color": color_score,
        "model": model_score,
        "description": description_score,
        "visible_details": visible_score,
        "location": location_score,
        "date": time_score,
        "gps_distance": gps_score,
    }
    reasons: dict[str, str] = {}
    if item_score >= 0.5:
        reasons["item"] = "Similar item name or visual item type"
    if category_score >= 0.65:
        reasons["category"] = f"Same or similar category: {lost.category or ai_category or found.category}"
    if brand_score >= 0.65:
        reasons["brand"] = f"Same or similar brand: {lost.brand or ai_brand or found.brand}"
    if color_score >= 0.65:
        reasons["color"] = f"Same or similar color: {lost.color or ai_color or found.color}"
    if model_score >= 0.65:
        reasons["model"] = "Same or similar model"
    if description_score >= 0.35:
        reasons["description"] = "Similar item description"
    if visible_score >= 0.3:
        reasons["visible_details"] = "Similar visible text or distinctive features"
    if location_score >= 0.3:
        reasons["location"] = "Similar reported and found locations"
    if time_score > 0:
        reasons["date"] = "Reported and found within a nearby date range"
    if gps_score >= 0.35:
        reasons["gps_distance"] = "Device location estimates place reports in a nearby campus area"
    return signals, reasons


def _report_preview(report: Report) -> dict[str, object]:
    return {
        "id": report.id,
        "item_name": report.item_name,
        "category": report.category,
        "brand": report.brand,
        "model": report.model,
        "color": report.color,
        "description": report.description,
        "location": report.location,
        "date_time": report.date_time,
        "image_url": f"/api/reports/{report.id}/image" if report.type == "FOUND" and report.image_url else None,
        "status": report.status,
        "created_at": report.created_at,
    }


def _match_level(score: int) -> str:
    if score >= 90:
        return "VERY_STRONG"
    if score >= 75:
        return "STRONG"
    if score >= 60:
        return "POSSIBLE"
    return "WEAK"


def find_potential_matches(db: Session, report_id: int | None = None) -> list[dict[str, object]]:
    """Score active opposite-type reports using explainable local signals."""
    target = db.get(Report, report_id) if report_id is not None else None
    if report_id is not None and target is None:
        return []
    if target is not None and target.status not in ACTIVE_STATUSES:
        return []

    if target is not None:
        opposite_type = "FOUND" if target.type == "LOST" else "LOST"
        candidates = db.scalars(
            select(Report)
            .where(Report.type == opposite_type, Report.status.in_(ACTIVE_STATUSES))
            .order_by(Report.created_at.desc())
            .limit(MAX_REPORTS_PER_TYPE)
        ).all()
        pairs = [(target, candidate) if target.type == "LOST" else (candidate, target) for candidate in candidates]
    else:
        lost_reports = db.scalars(
            select(Report).where(Report.type == "LOST", Report.status.in_(ACTIVE_STATUSES))
            .order_by(Report.created_at.desc()).limit(MAX_REPORTS_PER_TYPE)
        ).all()
        found_reports = db.scalars(
            select(Report).where(Report.type == "FOUND", Report.status.in_(ACTIVE_STATUSES))
            .order_by(Report.created_at.desc()).limit(MAX_REPORTS_PER_TYPE)
        ).all()
        pairs = [(lost, found) for lost in lost_reports for found in found_reports]

    suggestions: list[dict[str, object]] = []
    for lost, found in pairs:
        signals, reasons = _pair_signals(lost, found)
        base_score = sum(signals[key] * weight for key, weight in WEIGHTS.items())
        distance = gps_distance_km(lost, found)
        # GPS is a supporting signal: when both fixes are sufficiently accurate,
        # it replaces a small portion of the text score instead of inflating 100.
        score = round(base_score * 0.92 + signals["gps_distance"] * 8) if distance is not None else round(base_score)
        useful_signals = sum(value >= 0.45 for value in signals.values())
        if score < MIN_MATCH_SCORE or useful_signals < 2:
            continue
        suggestions.append({
            "lost_report_id": lost.id,
            "found_report_id": found.id,
            "item_name": lost.item_name,
            "category": lost.category or found.category or _ai_value(found, "category")[0],
            "lost_color": lost.color,
            "found_color": found.color or _ai_value(found, "color")[0],
            "lost_status": lost.status,
            "found_status": found.status,
            "match_score": score,
            "match_level": _match_level(score),
            "reasons": list(reasons.values()),
            "reason": "; ".join(reasons.values()) or "Some item details are similar",
            "matching_method": MATCHING_METHOD,
            "lost_report": _report_preview(lost),
            "found_report": _report_preview(found),
        })

    return sorted(
        suggestions,
        key=lambda match: match["match_score"] if isinstance(match["match_score"], int) else 0,
        reverse=True,
    )


def _review_status(db: Session, lost_id: int, found_id: int) -> MatchReview | None:
    return db.scalar(select(MatchReview).where(
        MatchReview.lost_report_id == lost_id,
        MatchReview.found_report_id == found_id,
    ))


def persist_match_suggestions(db: Session, matches: list[dict[str, object]], report_id: int | None = None) -> None:
    """Upsert each pair once and remove stale, unreviewed suggestions for a refreshed report."""
    pair_ids = {(int(str(row["lost_report_id"])), int(str(row["found_report_id"]))) for row in matches}
    if report_id is not None:
        existing = db.scalars(select(MatchReview).where(
            (MatchReview.lost_report_id == report_id) | (MatchReview.found_report_id == report_id),
            MatchReview.status == "POTENTIAL",
        )).all()
        for row in existing:
            if (row.lost_report_id, row.found_report_id) not in pair_ids:
                db.delete(row)

    for data in matches:
        lost_id = int(str(data["lost_report_id"]))
        found_id = int(str(data["found_report_id"]))
        review = _review_status(db, lost_id, found_id)
        if review is None:
            review = MatchReview(lost_report_id=lost_id, found_report_id=found_id, status="POTENTIAL")
            db.add(review)
        elif review.status != "POTENTIAL":
            # Refresh suggestions without rewriting a Staff decision.
            continue
        review.match_score = int(str(data["match_score"]))
        review.match_level = str(data["match_level"])
        reasons = data["reasons"]
        review.reasons = [str(reason) for reason in reasons] if isinstance(reasons, list) else []
        review.matching_method = str(data["matching_method"])
        review.updated_at = current_time()
    db.flush()


def match_responses(
    db: Session,
    report_id: int | None = None,
    *,
    persist: bool = False,
    include_dismissed: bool = True,
    include_review_note: bool = False,
) -> list[PotentialMatchRead]:
    """Build safe API responses for current scored pairs and saved Staff review states."""
    suggestions = find_potential_matches(db, report_id)
    if persist:
        persist_match_suggestions(db, suggestions, report_id)
    matches: list[PotentialMatchRead] = []
    for item in suggestions:
        lost_id, found_id = int(str(item["lost_report_id"])), int(str(item["found_report_id"]))
        review = _review_status(db, lost_id, found_id)
        db_status = review.status if review else "POTENTIAL"
        if db_status == "DISMISSED" and not include_dismissed:
            continue
        public_status = {"POTENTIAL": "SUGGESTED", "CONFIRMED": "REVIEWED", "DISMISSED": "DISMISSED"}.get(db_status, "SUGGESTED")
        matches.append(PotentialMatchRead(
            lost_report_id=lost_id,
            found_report_id=found_id,
            item_name=str(item["item_name"]),
            category=str(item["category"]) if item["category"] is not None else None,
            lost_color=str(item["lost_color"]) if item["lost_color"] is not None else None,
            found_color=str(item["found_color"]) if item["found_color"] is not None else None,
            lost_status=cast(ReportStatus, str(item["lost_status"])),
            found_status=cast(ReportStatus, str(item["found_status"])),
            reason=str(item["reason"]),
            review_status=cast(Literal["POTENTIAL", "CONFIRMED", "DISMISSED"], db_status),
            status=cast(Literal["SUGGESTED", "REVIEWED", "DISMISSED"], public_status),
            match_score=int(str(item["match_score"])),
            match_level=cast(Literal["VERY_STRONG", "STRONG", "POSSIBLE", "WEAK"], str(item["match_level"])),
            reasons=[str(reason) for reason in item["reasons"]] if isinstance(item["reasons"], list) else [],
            matching_method=str(item["matching_method"]),
            review_note=review.review_note if review and include_review_note else None,
            lost_report=MatchReportPreview.model_validate(item["lost_report"]),
            found_report=MatchReportPreview.model_validate(item["found_report"]),
            created_at=review.created_at if review else None,
            updated_at=review.updated_at if review else None,
        ))
    return matches
