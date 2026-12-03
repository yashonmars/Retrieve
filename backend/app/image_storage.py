"""Small local image-storage helpers for development uploads."""

from pathlib import Path
from pathlib import PurePosixPath
import os

MAX_IMAGE_BYTES = 5 * 1024 * 1024

# The upload directory stays separate from SQLite and can be configured without
# changing source code. Relative values are resolved from the backend folder.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UPLOAD_ROOT = BACKEND_ROOT / "uploads"
configured_upload_root = Path(os.getenv("FINDLY_UPLOAD_DIR") or str(DEFAULT_UPLOAD_ROOT)).expanduser()
UPLOAD_ROOT = configured_upload_root if configured_upload_root.is_absolute() else BACKEND_ROOT / configured_upload_root
FOUND_UPLOAD_DIR = UPLOAD_ROOT / "found_items"
PROFILE_PICTURE_DIR = UPLOAD_ROOT / "profile_pictures"

IMAGE_TYPES = {
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/webp": (
        ".webp",
        lambda data: len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    ),
}


def image_extension(content_type: str | None, contents: bytes) -> str | None:
    """Return a safe extension only when MIME type and file signature agree."""
    image_type = IMAGE_TYPES.get(content_type or "")
    if image_type is None or not image_type[1](contents):
        return None
    return image_type[0]


def resolve_found_image_path(image_url: str | None, found_upload_dir: Path) -> Path | None:
    """Resolve only Retrieve's stored Found-photo references inside the upload folder."""
    if not image_url:
        return None
    stored_reference = PurePosixPath(image_url.lstrip("/"))
    if len(stored_reference.parts) != 3 or stored_reference.parts[:2] != ("uploads", "found_items"):
        return None
    filename = stored_reference.parts[2]
    if Path(filename).name != filename or filename in {"", ".", ".."}:
        return None
    image_path = (found_upload_dir / filename).resolve()
    if image_path.parent != found_upload_dir.resolve() or not image_path.is_file():
        return None
    return image_path
