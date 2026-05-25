from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Attachment, Mail


router = APIRouter(prefix="/api", tags=["export"])


_INVALID = re.compile(r'[\x00-\x1f<>:"/\\|?*]')


def _slug(s: str, fallback: str = "untitled") -> str:
    if not s:
        return fallback
    s = unicodedata.normalize("NFC", s).strip()
    s = _INVALID.sub("_", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or fallback)[:80]


def _read_or_empty(rel: str | None) -> bytes:
    if not rel:
        return b""
    p = settings.storage_dir / rel
    try:
        return p.read_bytes()
    except OSError:
        return b""


def _build_zip(db: Session, mail_ids: list[str]) -> bytes:
    """Build the ZIP entirely in memory.

    For MVP scale (≤ ~5000 mails / ~5GB) this is fine and keeps the code
    correct. If exports start hitting memory pressure later, swap to a
    streaming impl using `stream-zip` or an on-disk temp file — same routes
    and headers, so no API change.
    """
    buf = io.BytesIO()
    seen_dirs: dict[str, int] = {}
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for mid in mail_ids:
            m = db.get(Mail, mid)
            if m is None:
                continue
            slug = _slug(m.subject, fallback="(no-subject)")
            base = f"{slug}__{m.id[:8]}"
            if base in seen_dirs:
                seen_dirs[base] += 1
                base = f"{base}_{seen_dirs[base]}"
            else:
                seen_dirs[base] = 0

            zf.writestr(f"{base}/raw.eml", _read_or_empty(m.raw_eml_path))
            zf.writestr(f"{base}/body.txt", _read_or_empty(m.body_text_path))
            zf.writestr(f"{base}/body.html", _read_or_empty(m.body_html_path))

            for a in m.attachments:
                data = _read_or_empty(a.disk_path)
                if not data:
                    continue
                sub = "inline" if a.is_inline else "attachments"
                fn = _slug(a.filename, fallback="attachment.bin")
                zf.writestr(f"{base}/{sub}/{fn}", data)
    return buf.getvalue()


@router.post("/export")
def export_mails(payload: dict = Body(...), db: Session = Depends(get_db)):
    ids = payload.get("mail_ids") or payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "mail_ids[] required")
    rows = (
        db.query(Mail.id)
        .filter(Mail.id.in_(ids), Mail.deleted_at.is_(None))
        .all()
    )
    valid_ids = [r[0] for r in rows]
    if not valid_ids:
        raise HTTPException(404, "no exportable mails")

    blob = _build_zip(db, valid_ids)
    fname = f"mails-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}.zip"
    headers = {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "Content-Length": str(len(blob)),
    }
    return Response(content=blob, media_type="application/zip", headers=headers)
