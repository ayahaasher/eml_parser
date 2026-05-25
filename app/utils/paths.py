from __future__ import annotations
from app.utils.clock import utcnow

import re
import unicodedata
from datetime import datetime
from pathlib import Path

from app.config import settings


_INVALID = re.compile(r'[\x00-\x1f<>:"/\\|?*]')


def safe_filename(name: str, fallback: str = "file") -> str:
    """Return a filesystem-safe filename. Drops control chars and reserved chars."""
    if not name:
        return fallback
    name = unicodedata.normalize("NFC", name)
    name = _INVALID.sub("_", name).strip(" .")
    if not name:
        return fallback
    return name[:200]


def mail_storage_dir(mail_id: str, when: datetime | None = None) -> Path:
    """storage/{yyyy-mm}/{mail_id前2位}/{mail_id}/"""
    when = when or utcnow()
    bucket = mail_id[:2] if len(mail_id) >= 2 else "_"
    p = settings.storage_dir / when.strftime("%Y-%m") / bucket / mail_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_safe_relpath(p: str) -> bool:
    """Reject absolute paths and any '..' component (zip-slip defense)."""
    if not p:
        return False
    pure = Path(p)
    if pure.is_absolute():
        return False
    parts = pure.parts
    return ".." not in parts and not any(part.startswith("/") for part in parts)
