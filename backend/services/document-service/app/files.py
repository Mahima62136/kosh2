"""File rules: which types are accepted, how names are cleaned, and where objects are stored."""

import hashlib
import posixpath
import re
from uuid import UUID

ALLOWED_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")


def clean_filename(raw: str | None) -> str:
    """Keeps the last path part only, drops characters that are unsafe in headers and paths."""
    name = posixpath.basename((raw or "").replace("\\", "/")).strip()
    name = _UNSAFE.sub("_", name).strip(" .")
    return name[:255] or "document"


def extension_of(filename: str) -> str:
    return posixpath.splitext(filename.lower())[1]


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def storage_key(scope: str, owner_id: str, document_id: UUID, filename: str) -> str:
    """Objects are named by id, never by the user's filename. Reference files share one prefix."""
    ext = extension_of(filename)
    if scope == "reference":
        return f"reference/{document_id}{ext}"
    return f"{owner_id}/{document_id}{ext}"
