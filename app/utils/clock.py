from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Naive UTC `datetime` for SQLite columns; replaces deprecated `datetime.utcnow()`."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
