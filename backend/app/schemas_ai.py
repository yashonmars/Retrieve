"""Validated input and output shapes for Found-item computer vision."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FieldConfidence(BaseModel):
    """Model-estimated evidence scores for each visible field."""

    model_config = ConfigDict(extra="forbid")

    item: float = Field(ge=0, le=1)
    category: float = Field(ge=0, le=1)
    color: float = Field(ge=0, le=1)
    brand: float = Field(ge=0, le=1)
    visible_text: float = Field(ge=0, le=1)
    characteristics: float = Field(ge=0, le=1)
    description: float = Field(ge=0, le=1)
    model: float = Field(default=0, ge=0, le=1)
    distinctive_features: float = Field(default=0, ge=0, le=1)


class VisionModelOutput(BaseModel):
    """Strict JSON shape requested from the vision model."""

    model_config = ConfigDict(extra="forbid")

    item: str = Field(max_length=120)
    category: str = Field(max_length=80)
    color: str = Field(max_length=80)
    brand: str = Field(max_length=120)
    visible_text: str = Field(max_length=1000)
    characteristics: str = Field(max_length=500)
    description: str = Field(max_length=500)
    confidence: FieldConfidence
    model: str = Field(default="Unknown", max_length=120)
    distinctive_features: list[str] = Field(default_factory=list, max_length=12)


class FoundImageAnalysis(VisionModelOutput):
    """API response shown to the Finder for review."""

    overall_confidence: float = Field(ge=0, le=1)
    status: Literal["analyzed", "low_confidence", "no_detection"]
    message: str
    analysis_token: str | None = None


class AITextField(BaseModel):
    """One AI suggestion and its model-estimated confidence."""

    value: str | None
    confidence: float = Field(ge=0, le=1)


class AITextListField(BaseModel):
    """A list of readable words or visible characteristics and its confidence."""

    value: list[str]
    confidence: float = Field(ge=0, le=1)


class ReportAIAnalysisRead(BaseModel):
    """Saved analysis linked to a report, safe to return to its authorized viewers."""

    id: int
    report_id: int
    item_type: AITextField
    category: AITextField
    color: AITextField
    brand: AITextField
    model: AITextField
    visible_text: AITextListField
    visual_description: AITextField
    distinctive_features: AITextListField
    overall_confidence: float = Field(ge=0, le=1)
    provider: str
    analysis_status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
    created_at: datetime
    updated_at: datetime
