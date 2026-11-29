"""Save validated visual suggestions separately from final report fields."""

from sqlalchemy.orm import Session

from ..models import ReportAIAnalysis, current_time
from ..schemas_ai import FoundImageAnalysis


def optional_value(value: str) -> str | None:
    """Represent the model's explicit unknown/not-detected labels as NULL."""
    return None if value.strip().casefold() in {"", "unknown", "not detected", "none", "null"} else value.strip()


def report_analysis_fields(result: FoundImageAnalysis) -> dict:
    """Map the Stage 7 analysis response into the existing report-analysis table."""
    confidence = result.confidence.model_dump()
    features = result.distinctive_features
    if not features and result.characteristics != "Unknown":
        features = [result.characteristics]
    visible_text = [] if result.visible_text.casefold() == "not detected" else [result.visible_text]
    feature_confidence = max(confidence.get("distinctive_features", 0), confidence.get("characteristics", 0)) if features else 0
    return {
        "item_type": optional_value(result.item),
        "category": optional_value(result.category),
        "color": optional_value(result.color),
        "brand": optional_value(result.brand),
        "model": optional_value(result.model),
        "visible_text": visible_text,
        "visual_description": optional_value(result.description),
        "distinctive_features": features,
        "field_confidence": {
            "item_type": confidence["item"],
            "category": confidence["category"],
            "color": confidence["color"],
            "brand": confidence["brand"],
            "model": confidence["model"],
            "visible_text": confidence["visible_text"],
            "visual_description": confidence["description"],
            "distinctive_features": feature_confidence,
        },
        "overall_confidence": result.overall_confidence,
        "analysis_status": "COMPLETED",
        "provider": "ollama",
        "updated_at": current_time(),
    }


def store_report_analysis(db: Session, report_id: int, result: FoundImageAnalysis) -> ReportAIAnalysis:
    """Insert or update the existing one-row-per-report AI analysis record."""
    saved = db.query(ReportAIAnalysis).filter(ReportAIAnalysis.report_id == report_id).one_or_none()
    if saved is None:
        saved = ReportAIAnalysis(report_id=report_id)
        db.add(saved)
    for name, value in report_analysis_fields(result).items():
        setattr(saved, name, value)
    return saved
