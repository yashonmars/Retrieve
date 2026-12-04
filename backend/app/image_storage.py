"""Small local image-storage helpers for development uploads."""

from pathlib import Path
from pathlib import PurePosixPath
import os
from uuid import uuid4

# Leave room for multipart form overhead below Vercel's 4.5 MB function limit.
MAX_IMAGE_BYTES = 4 * 1024 * 1024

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


def _blob_is_configured() -> bool:
    return bool(os.getenv("BLOB_STORE_ID", "").strip())


def _blob_path(reference: str | None) -> str | None:
    if not reference or not reference.startswith("blob:"):
        return None
    path = reference.removeprefix("blob:")
    if not path or path.startswith("/") or ".." in PurePosixPath(path).parts:
        return None
    return path


async def store_image(folder: str, extension: str, content_type: str, contents: bytes) -> str:
    """Store an image in private Vercel Blob when configured, disk otherwise."""
    filename = f"{uuid4().hex}{extension}"
    if _blob_is_configured():
        from vercel import blob

        result = await blob.put_blob(
            f"{folder}/{filename}",
            contents,
            access="private",
            content_type=content_type,
        )
        return f"blob:{result.pathname}"

    if os.getenv("APP_ENV", "development").casefold() == "production":
        raise RuntimeError("Vercel Blob is required when APP_ENV=production.")

    local_folder = FOUND_UPLOAD_DIR if folder == "found_items" else PROFILE_PICTURE_DIR
    local_folder.mkdir(parents=True, exist_ok=True)
    (local_folder / filename).write_bytes(contents)
    if folder == "found_items":
        return f"/uploads/found_items/{filename}"
    return filename


async def load_image(reference: str | None, folder: str) -> tuple[bytes, str] | None:
    """Read a private Blob or legacy local file, returning its verified media type."""
    blob_path = _blob_path(reference or "")
    if blob_path is not None:
        from vercel import blob

        result = await blob.get_blob(blob_path, access="private")
        content_type = result.metadata.content_type or ""
        return result.body, content_type

    if folder == "found_items":
        path = resolve_found_image_path(reference, FOUND_UPLOAD_DIR)
    else:
        if not reference or Path(reference).name != reference:
            return None
        candidate = (PROFILE_PICTURE_DIR / reference).resolve()
        path = candidate if candidate.parent == PROFILE_PICTURE_DIR.resolve() and candidate.is_file() else None
    if path is None:
        return None
    suffix_types = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    content_type = suffix_types.get(path.suffix.lower())
    if content_type is None:
        return None
    return path.read_bytes(), content_type


async def delete_image(reference: str | None, folder: str) -> None:
    """Delete a stored image by its server-created reference."""
    blob_path = _blob_path(reference or "")
    if blob_path is not None:
        from vercel import blob

        await blob.delete_blob(blob_path)
        return
    if folder == "found_items":
        path = resolve_found_image_path(reference, FOUND_UPLOAD_DIR)
    else:
        if not reference or Path(reference).name != reference:
            return
        candidate = (PROFILE_PICTURE_DIR / reference).resolve()
        path = candidate if candidate.parent == PROFILE_PICTURE_DIR.resolve() else None
    if path is not None:
        path.unlink(missing_ok=True)
