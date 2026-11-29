"""Short-lived signatures that bind draft AI analysis to its user and image."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac

import jwt

from ..auth import get_jwt_secret
from ..schemas_ai import FoundImageAnalysis


ANALYSIS_TOKEN_TTL = timedelta(hours=24)
ANALYSIS_TOKEN_PURPOSE = "findly-found-image-analysis"


class InvalidAnalysisToken(Exception):
    """The draft analysis token is expired or does not match this request."""


def issue_analysis_token(user_id: int, image: bytes, result: FoundImageAnalysis) -> str:
    """Sign the validated suggestion and its image/user binding for report submission."""
    now = datetime.now(timezone.utc)
    claims = {
        "purpose": ANALYSIS_TOKEN_PURPOSE,
        "sub": str(user_id),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "analysis": result.model_dump(exclude={"analysis_token"}),
        "iat": now,
        "exp": now + ANALYSIS_TOKEN_TTL,
    }
    return jwt.encode(claims, get_jwt_secret(), algorithm="HS256")


def read_analysis_token(token: str, user_id: int, image: bytes) -> FoundImageAnalysis:
    """Return a schema-validated result only for the same user and uploaded image."""
    try:
        claims = jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
        if claims.get("purpose") != ANALYSIS_TOKEN_PURPOSE or claims.get("sub") != str(user_id):
            raise InvalidAnalysisToken
        submitted_hash = hashlib.sha256(image).hexdigest()
        if not hmac.compare_digest(str(claims.get("image_sha256", "")), submitted_hash):
            raise InvalidAnalysisToken
        return FoundImageAnalysis.model_validate(claims.get("analysis"))
    except (jwt.InvalidTokenError, TypeError, ValueError) as error:
        if isinstance(error, InvalidAnalysisToken):
            raise
        raise InvalidAnalysisToken from error
