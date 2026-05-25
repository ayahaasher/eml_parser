"""Runtime settings persisted in the `setting` table.

Two-layer config model:
- Boot-time defaults live in `app/config.py` (env vars, paths)
- Runtime tunables (retention days, trusted domains) live here

Frontend reads via GET /api/settings; writes via PATCH /api/settings.
"""
from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app.models import Setting


# key -> (default_value, description, allowed_values_or_None)
KNOWN: dict[str, tuple[str, str]] = {
    "trash_retention_days": ("30", "回收站保留天数；超过自动彻底删除"),
    "trusted_image_domains": ("[]", "远程图片自动放行的域名白名单（JSON 数组）"),
}


def _row(db: Session, key: str) -> Setting | None:
    return db.get(Setting, key)


def get(db: Session, key: str, default: str | None = None) -> str:
    row = _row(db, key)
    if row is not None:
        return row.value
    if default is not None:
        return default
    return KNOWN.get(key, ("", ""))[0]


def get_int(db: Session, key: str, default: int) -> int:
    try:
        return int(get(db, key, str(default)))
    except (TypeError, ValueError):
        return default


def get_json(db: Session, key: str, default):
    raw = get(db, key)
    try:
        return json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default


def set_value(db: Session, key: str, value: str) -> None:
    row = _row(db, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value
    db.flush()


def all_settings(db: Session) -> dict:
    rows = db.query(Setting).all()
    out = {key: default for key, (default, _) in KNOWN.items()}
    for r in rows:
        out[r.key] = r.value
    return out
