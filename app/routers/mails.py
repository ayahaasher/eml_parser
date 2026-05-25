from __future__ import annotations

import shutil
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Attachment, DomainOrg, Mail, MailTag, Tag
from app.services.indexer import fts_match_ids, remove_from_index
from app.services.orgs import extract_domain, get_org_map
from app.utils.clock import utcnow


router = APIRouter(prefix="/api", tags=["mails"])


def _ok(data):
    return JSONResponse({"ok": True, "data": data})


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        # accept "YYYY-MM-DD" or full ISO
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _build_filters(
    db: Session,
    *,
    deleted: bool,
    q: str | None,
    date_from: str | None,
    date_to: str | None,
    has_attachment: str | None,
    tag_ids: list[int] | None = None,
):
    """Returns (where_clauses, optional ordered_id_list_for_fts)."""
    clauses = [Mail.deleted_at.is_not(None) if deleted else Mail.deleted_at.is_(None)]
    fts_ids: list[str] | None = None

    if q:
        ids = fts_match_ids(db, q)
        like = f"%{q}%"
        like_rows = db.execute(
            select(Mail.id).where(or_(Mail.subject.ilike(like), Mail.from_addr.ilike(like), Mail.from_name.ilike(like)))
        ).all()
        like_ids = [r[0] for r in like_rows]
        seen = set()
        merged: list[str] = []
        for mid in ids + like_ids:
            if mid not in seen:
                seen.add(mid)
                merged.append(mid)
        if not merged:
            merged = ["__none__"]
        fts_ids = merged
        clauses.append(Mail.id.in_(merged))

    df = _parse_iso(date_from)
    dt = _parse_iso(date_to)
    if df:
        clauses.append(Mail.date_utc >= df)
    if dt:
        clauses.append(Mail.date_utc <= dt)

    if has_attachment == "yes":
        clauses.append(Mail.has_attachments.is_(True))
    elif has_attachment == "no":
        clauses.append(Mail.has_attachments.is_(False))

    if tag_ids:
        # mail must have ALL given tags (Gmail semantics: AND across tag chips)
        tag_match_ids = (
            db.execute(
                select(MailTag.mail_id)
                .where(MailTag.tag_id.in_(tag_ids))
                .group_by(MailTag.mail_id)
                .having(func.count(MailTag.tag_id) == len(set(tag_ids)))
            ).scalars().all()
        )
        clauses.append(Mail.id.in_(tag_match_ids or ["__none__"]))

    return clauses, fts_ids


def _serialize_list(db: Session, items: list[Mail]) -> list[dict]:
    ids = [m.id for m in items]
    counts: dict[str, int] = {}
    tags_by_mail: dict[str, list[dict]] = {}
    if ids:
        rows = db.execute(
            select(Attachment.mail_id, func.count(Attachment.id))
            .where(Attachment.mail_id.in_(ids), Attachment.is_inline.is_(False))
            .group_by(Attachment.mail_id)
        ).all()
        counts = {mid: int(cnt) for mid, cnt in rows}

        tag_rows = db.execute(
            select(MailTag.mail_id, Tag)
            .join(Tag, Tag.id == MailTag.tag_id)
            .where(MailTag.mail_id.in_(ids))
            .order_by(Tag.name)
        ).all()
        for mid, t in tag_rows:
            tags_by_mail.setdefault(mid, []).append({"id": t.id, "name": t.name, "color": t.color})

    # Build org lookup map for from_addr domains
    from_domains: set[str] = set()
    for m in items:
        d = extract_domain(m.from_addr)
        if d:
            from_domains.add(d)
    org_map = get_org_map(db, from_domains) if from_domains else {}

    return [
        {
            "id": m.id,
            "subject": m.subject,
            "from_addr": m.from_addr,
            "from_name": m.from_name,
            "from_org": org_map.get(extract_domain(m.from_addr) or "", None),
            "date_utc": m.date_utc.isoformat() if m.date_utc else None,
            "has_attachments": m.has_attachments,
            "attachment_count": counts.get(m.id, 0),
            "size_bytes": m.size_bytes,
            "deleted_at": m.deleted_at.isoformat() if m.deleted_at else None,
            "tags": tags_by_mail.get(m.id, []),
        }
        for m in items
    ]


def _list_query(
    db: Session,
    *,
    deleted: bool,
    page: int,
    page_size: int,
    q: str | None,
    date_from: str | None,
    date_to: str | None,
    has_attachment: str | None,
    tag_ids: list[int] | None = None,
):
    clauses, fts_ids = _build_filters(
        db, deleted=deleted, q=q, date_from=date_from, date_to=date_to,
        has_attachment=has_attachment, tag_ids=tag_ids,
    )
    base = select(Mail).where(and_(*clauses))
    total = db.scalar(select(func.count()).select_from(Mail).where(and_(*clauses))) or 0

    if fts_ids and fts_ids != ["__none__"]:
        # preserve relevance ordering when q is set
        ordering = {mid: i for i, mid in enumerate(fts_ids)}
        items = db.scalars(base).all()
        items.sort(key=lambda m: ordering.get(m.id, 1_000_000))
    else:
        items = db.scalars(
            base.order_by(Mail.date_utc.desc().nullslast(), Mail.created_at.desc())
        ).all()

    sliced = items[(page - 1) * page_size : (page - 1) * page_size + page_size]
    return total, sliced


@router.get("/mails")
def list_mails(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    q: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    has_attachment: str | None = Query(None, pattern="^(yes|no)$"),
    tags: str | None = Query(None, description="comma-separated tag ids"),
    db: Session = Depends(get_db),
):
    tag_ids = [int(x) for x in tags.split(",") if x.strip().isdigit()] if tags else None
    total, items = _list_query(
        db, deleted=False, page=page, page_size=page_size,
        q=q, date_from=date_from, date_to=date_to, has_attachment=has_attachment,
        tag_ids=tag_ids,
    )
    return _ok({
        "items": _serialize_list(db, items),
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/trash")
def list_trash(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    q: str | None = None,
    db: Session = Depends(get_db),
):
    total, items = _list_query(
        db, deleted=True, page=page, page_size=page_size,
        q=q, date_from=None, date_to=None, has_attachment=None,
    )
    return _ok({
        "items": _serialize_list(db, items),
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.delete("/mails")
def soft_delete_mails(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids[] required")

    now = utcnow()
    affected = (
        db.query(Mail)
        .filter(Mail.id.in_(ids), Mail.deleted_at.is_(None))
        .update({Mail.deleted_at: now}, synchronize_session=False)
    )
    db.commit()
    return _ok({"deleted": affected})


@router.post("/mails/restore")
def restore_mails(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids[] required")

    affected = (
        db.query(Mail)
        .filter(Mail.id.in_(ids), Mail.deleted_at.is_not(None))
        .update({Mail.deleted_at: None}, synchronize_session=False)
    )
    db.commit()
    return _ok({"restored": affected})


def _purge_one(db: Session, mail: Mail) -> None:
    """Remove a single mail's DB rows + FTS entry + on-disk dir.

    Storage layout: storage/{yyyy-mm}/{2-prefix}/{mail_id}/.
    We delete that mail-specific directory only; the parent buckets stay.
    """
    # Delete children first to satisfy FK constraints (cascade only triggers when objects are loaded)
    db.execute(delete(Attachment).where(Attachment.mail_id == mail.id))
    db.execute(delete(MailTag).where(MailTag.mail_id == mail.id))
    remove_from_index(db, mail.id)
    db.delete(mail)

    if mail.body_text_path:
        full = (settings.storage_dir / mail.body_text_path).resolve()
        try:
            mail_dir = full.parent
            storage_root = settings.storage_dir.resolve()
            if storage_root in mail_dir.parents and mail_dir != storage_root:
                shutil.rmtree(mail_dir, ignore_errors=True)
        except OSError:
            pass


@router.delete("/trash")
def purge_mails(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    """Permanently delete the given trashed mails (DB + FTS + disk)."""
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids[] required")
    rows = (
        db.query(Mail).filter(Mail.id.in_(ids), Mail.deleted_at.is_not(None)).all()
    )
    n = 0
    for m in rows:
        _purge_one(db, m)
        n += 1
    db.commit()
    return _ok({"purged": n})


@router.post("/trash/empty")
def empty_trash(db: Session = Depends(get_db)):
    rows = db.query(Mail).filter(Mail.deleted_at.is_not(None)).all()
    n = 0
    for m in rows:
        _purge_one(db, m)
        n += 1
    db.commit()
    return _ok({"purged": n})


def cleanup_expired_trash(db: Session, retention_days: int | None = None) -> int:
    """Delete trash entries older than retention. Called by background loop."""
    from app.services import runtime_config as rc
    if retention_days is None:
        retention_days = rc.get_int(db, "trash_retention_days", settings.trash_retention_days)
    if retention_days <= 0:
        return 0  # 0 = never auto-clean (forever)
    cutoff = utcnow() - timedelta(days=retention_days)
    rows = (
        db.query(Mail)
        .filter(Mail.deleted_at.is_not(None), Mail.deleted_at < cutoff)
        .all()
    )
    n = 0
    for m in rows:
        _purge_one(db, m)
        n += 1
    db.commit()
    return n


@router.get("/mails/{mail_id}")
def get_mail(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None or m.deleted_at is not None:
        raise HTTPException(404, "mail not found")

    body_text = ""
    has_html = False
    if m.body_text_path:
        p = settings.storage_dir / m.body_text_path
        if p.is_file():
            try:
                body_text = p.read_text(encoding="utf-8")
            except OSError:
                body_text = ""
    if m.body_html_path:
        p = settings.storage_dir / m.body_html_path
        if p.is_file():
            try:
                has_html = p.stat().st_size > 0
            except OSError:
                has_html = False

    tag_rows = db.execute(
        select(Tag).join(MailTag, MailTag.tag_id == Tag.id).where(MailTag.mail_id == mail_id).order_by(Tag.name)
    ).scalars().all()

    # Build org maps for all addresses
    all_addrs: list[str] = [m.from_addr] + (m.to_addrs_json or []) + (m.cc_addrs_json or [])
    domains: set[str] = set()
    addr_domain: dict[str, str] = {}
    for addr in all_addrs:
        d = extract_domain(addr)
        if d:
            domains.add(d)
            addr_domain[addr] = d
    org_map = get_org_map(db, domains) if domains else {}

    to_orgs: dict[str, str] | None = None
    for addr in m.to_addrs_json or []:
        d = addr_domain.get(addr)
        if d and d in org_map:
            if to_orgs is None:
                to_orgs = {}
            to_orgs[addr] = org_map[d]

    cc_orgs: dict[str, str] | None = None
    for addr in m.cc_addrs_json or []:
        d = addr_domain.get(addr)
        if d and d in org_map:
            if cc_orgs is None:
                cc_orgs = {}
            cc_orgs[addr] = org_map[d]

    from_domain = addr_domain.get(m.from_addr)
    from_org = org_map.get(from_domain) if from_domain else None

    return _ok({
        "id": m.id,
        "subject": m.subject,
        "from_addr": m.from_addr,
        "from_name": m.from_name,
        "from_org": from_org,
        "to_orgs": to_orgs,
        "cc_orgs": cc_orgs,
        "to_addrs": m.to_addrs_json or [],
        "cc_addrs": m.cc_addrs_json or [],
        "bcc_addrs": m.bcc_addrs_json or [],
        "date_utc": m.date_utc.isoformat() if m.date_utc else None,
        "size_bytes": m.size_bytes,
        "body_text": body_text,
        "has_html": has_html,
        "full_html_url": f"/api/mails/{m.id}/full.html",
        "body_html_url": f"/api/mails/{m.id}/body.html",
        "body_text_url": f"/api/mails/{m.id}/body.txt",
        "raw_eml_url": f"/api/mails/{m.id}/raw.eml",
        "tags": [{"id": t.id, "name": t.name, "color": t.color} for t in tag_rows],
        "attachments": [
            {
                "id": a.id,
                "filename": a.filename,
                "content_type": a.content_type,
                "size_bytes": a.size_bytes,
                "is_inline": a.is_inline,
            }
            for a in m.attachments
            if not a.is_inline
        ],
    })
