from __future__ import annotations

import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Attachment, Mail
from app.services import runtime_config as rc
from app.services.sanitizer import sanitize_html


router = APIRouter(prefix="/api", tags=["files"])


def _trusted(db: Session) -> list[str]:
    return rc.get_json(db, "trusted_image_domains", [])


def _resolve(rel: str | None):
    if not rel:
        raise HTTPException(404, "no such file")
    p = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in p.parents and p != settings.storage_dir.resolve():
        raise HTTPException(403, "path traversal blocked")
    if not p.is_file():
        raise HTTPException(404, "file missing")
    return p


def _content_disposition(filename: str, disposition: str) -> str:
    quoted = quote(filename, safe="")
    return f"{disposition}; filename*=UTF-8''{quoted}"


_IFRAME_CSS = """
<style>
  body { font-family: 'Inter', system-ui, -apple-system, 'PingFang SC', sans-serif; color: #1a1a1a; padding: 0; margin: 0; line-height: 1.6; word-wrap: break-word; }
  body.dark { color: #e4e4e7; background: #18181b; }
  img { max-width: 100%; height: auto; }
  blockquote { border-left: 2px solid #d4d4d8; padding-left: 12px; color: #71717a; margin: 8px 0; }
  pre, code { font-family: 'JetBrains Mono', ui-monospace, monospace; }
  a { color: #0284c7; }
</style>
"""


@router.get("/mails/{mail_id}/body.html", response_class=HTMLResponse)
def mail_body_html(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None or m.deleted_at is not None:
        raise HTTPException(404, "mail not found")
    p = _resolve(m.body_html_path)
    raw = p.read_text(encoding="utf-8")

    cid_map = {a.content_id.strip("<>"): a.id for a in m.attachments if a.content_id}
    cleaned = sanitize_html(raw, cid_map, _trusted(db))
    html = f"<!doctype html><meta charset='utf-8'>{_IFRAME_CSS}<body>{cleaned}</body>"
    return HTMLResponse(html)


@router.get("/mails/{mail_id}/full.html", response_class=HTMLResponse)
def mail_full_html(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None or m.deleted_at is not None:
        raise HTTPException(404, "mail not found")
    p = _resolve(m.body_html_path)
    raw = p.read_text(encoding="utf-8")

    cid_map = {a.content_id.strip("<>"): a.id for a in m.attachments if a.content_id}
    cleaned = sanitize_html(raw, cid_map, _trusted(db))
    html = (
        "<!doctype html><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:16px;}img{max-width:100%;height:auto;}</style>"
        f"<body>{cleaned}</body>"
    )
    return HTMLResponse(html)


@router.get("/mails/{mail_id}/body.txt")
def mail_body_text(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None or m.deleted_at is not None:
        raise HTTPException(404, "mail not found")
    p = _resolve(m.body_text_path)
    return FileResponse(p, media_type="text/plain; charset=utf-8")


@router.get("/mails/{mail_id}/raw.eml")
def mail_raw(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None or m.deleted_at is not None:
        raise HTTPException(404, "mail not found")
    p = _resolve(m.raw_eml_path)
    return FileResponse(p, media_type="message/rfc822")


@router.get("/attachments/{att_id}")
def get_attachment(
    att_id: str,
    disposition: str = Query("attachment", pattern="^(attachment|inline)$"),
    db: Session = Depends(get_db),
):
    a = db.get(Attachment, att_id)
    if a is None:
        raise HTTPException(404, "attachment not found")
    p = _resolve(a.disk_path)
    headers = {"Content-Disposition": _content_disposition(a.filename, disposition)}
    return FileResponse(p, media_type=a.content_type or "application/octet-stream", headers=headers)
