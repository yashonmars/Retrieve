"""Ollama-backed computer vision for Finder-submitted item photos."""

import base64
import json
import os

import httpx
from pydantic import ValidationError

from ..schemas_ai import FoundImageAnalysis, VisionModelOutput

UNKNOWN_FIELDS = ("item", "category", "color", "brand", "characteristics", "description", "model")
NOT_DETECTED_FIELDS = ("visible_text",)
LOW_CONFIDENCE_CUTOFF = 0.40
AUTOFILL_CONFIDENCE = 0.65

SYSTEM_PROMPT = """You inspect one photo of a found campus item and return only the requested JSON.
Describe only visual evidence in this image. Never guess a brand, logo, color, object type,
or text from context. Brand must be readable on the item or shown by a clearly visible logo.
For visible_text, transcribe only text you can read; otherwise return exactly 'Not detected'.
Never copy serial numbers or infer the item's owner or identity.
For item, category, color, brand, model, characteristics, or description, return exactly 'Unknown'
when the image does not support a useful answer. Be especially cautious with blurry, dark,
cropped, or distant images. Confidence values are your best estimate from this image only,
between 0 and 1; use 0 for unknown or not detected values. Do not include guesses to fill fields."""

USER_PROMPT = """Inspect this found-item photo. Return:
- item: the visible object type, or Unknown
- category: a broad category such as Electronics, Clothing, Drinkware, or Books, or Unknown
- color: only a clearly visible main color, or Unknown
- brand: only a readable brand name or unmistakable visible logo, or Unknown
- visible_text: readable text copied as seen, or Not detected
- characteristics: short visible details such as shape, pattern, or parts, or Unknown
- model: only a model identifier that is clearly printed or visually distinctive, otherwise Unknown
- distinctive_features: a short list of visible marks, shapes, or patterns; use an empty list if none are clear
- description: one short, cautious description based only on visible details, or Unknown
- confidence: a 0 to 1 visual-evidence score for every field above, including model and distinctive_features
Do not infer the place, owner, date, or circumstances where the item was found."""


class VisionProviderUnavailable(Exception):
    """Ollama is not running, the model is missing, or it returned an error."""


class VisionProviderTimeout(Exception):
    """The local vision model did not respond before the configured timeout."""


class VisionProviderRateLimited(Exception):
    """The configured model service asked Retrieve to slow down."""


class VisionInvalidResponse(Exception):
    """The model response could not be validated against our schema."""


def _get_timeout_seconds() -> float:
    try:
        return max(1.0, float(os.getenv("VISION_TIMEOUT_SECONDS", "60")))
    except ValueError:
        return 60.0


async def request_vision_model(contents: bytes, content_type: str) -> VisionModelOutput:
    """Send an image to the local Ollama chat API and validate its JSON response."""
    api_url = os.getenv("VISION_API_URL", "http://localhost:11434/api/chat")
    model_name = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
    body = {
        "model": model_name,
        "stream": False,
        "format": VisionModelOutput.model_json_schema(),
        "options": {"temperature": 0, "num_predict": 512},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_PROMPT,
                "images": [base64.b64encode(contents).decode("ascii")],
            },
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=_get_timeout_seconds()) as client:
            response = await client.post(api_url, json=body)
            response.raise_for_status()
            response_body = response.json()
        model_text = response_body["message"]["content"]
        parsed = json.loads(model_text)
        return VisionModelOutput.model_validate(parsed)
    except httpx.TimeoutException as error:
        raise VisionProviderTimeout from error
    except httpx.RequestError as error:
        raise VisionProviderUnavailable from error
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429:
            raise VisionProviderRateLimited from error
        raise VisionProviderUnavailable from error
    except (KeyError, TypeError, ValueError, ValidationError) as error:
        raise VisionInvalidResponse from error


def _safe_value(value: str, confidence: float, unknown_value: str) -> tuple[str, float]:
    """Replace empty and very-low-confidence guesses with an honest sentinel."""
    cleaned = value.strip()
    if not cleaned or cleaned.casefold() in {"unknown", "not detected", "none", "null"}:
        return unknown_value, 0.0
    if confidence < LOW_CONFIDENCE_CUTOFF:
        return unknown_value, 0.0
    return cleaned, confidence


def _safe_features(features: list[str], confidence: float) -> tuple[list[str], float]:
    """Keep only concise visible features when the model has enough evidence."""
    if confidence < LOW_CONFIDENCE_CUTOFF:
        return [], 0.0
    cleaned = [feature.strip()[:160] for feature in features if feature.strip()]
    return cleaned[:12], confidence if cleaned else 0.0


async def analyze_found_image(contents: bytes, content_type: str) -> FoundImageAnalysis:
    """Analyze one in-memory image and return cautious suggestions and confidence."""
    model_output = await request_vision_model(contents, content_type)
    values = model_output.model_dump()
    scores = values["confidence"]

    for field in UNKNOWN_FIELDS:
        values[field], scores[field] = _safe_value(values[field], scores[field], "Unknown")
    for field in NOT_DETECTED_FIELDS:
        values[field], scores[field] = _safe_value(values[field], scores[field], "Not detected")
    values["distinctive_features"], scores["distinctive_features"] = _safe_features(
        values["distinctive_features"], scores["distinctive_features"]
    )

    average_confidence = round(sum(scores.values()) / len(scores), 2)
    known_values = [values[field] for field in (*UNKNOWN_FIELDS, *NOT_DETECTED_FIELDS)]
    has_detection = any(value not in {"Unknown", "Not detected"} for value in known_values)
    if not has_detection and not values["distinctive_features"]:
        status = "no_detection"
        message = "No clear item details were detected. Please describe the item yourself."
    elif max(scores.values()) < AUTOFILL_CONFIDENCE:
        status = "low_confidence"
        message = "The image is unclear. Please review every suggestion and fill in missing details."
    else:
        status = "analyzed"
        message = "AI suggestions — please review before submitting."

    return FoundImageAnalysis(
        **values,
        overall_confidence=average_confidence,
        status=status,
        message=message,
    )
