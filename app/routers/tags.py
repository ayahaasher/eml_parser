from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Mail, MailTag, Tag


router = APIRouter(prefix="/api", tags=["tags"])

PALETTE = ["sky", "rose", "amber", "emerald", "violet", "indigo", "stone"]


def _ok(data):
    return JSONResponse({"ok": True, "data": data})


def _serialize_tag(t: Tag, count: int = 0) -> dict:
    return {"id": t.id, "name": t.name, "color": t.color, "count": count}


@router.get("/tags")
def list_tags(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Tag, func.count(MailTag.mail_id))
        .outerjoin(MailTag, MailTag.tag_id == Tag.id)
        .outerjoin(Mail, (Mail.id == MailTag.mail_id) & Mail.deleted_at.is_(None))
        .group_by(Tag.id)
        .order_by(Tag.name)
    ).all()
    items = []
    for t, count in rows:
        items.append(_serialize_tag(t, count or 0))
    return _ok({"items": items, "palette": PALETTE})


@router.post("/tags")
def create_tag(payload: dict = Body(...), db: Session = Depends(get_db)):
    name = (payload.get("name") or "").strip()
    color = (payload.get("color") or "sky").strip()
    if not name:
        raise HTTPException(400, "name required")
    if color not in PALETTE:
        color = "sky"
    if len(name) > 64:
        raise HTTPException(400, "name too long")
    existing = db.scalar(select(Tag).where(Tag.name == name))
    if existing:
        return _ok(_serialize_tag(existing, 0))
    t = Tag(name=name, color=color)
    db.add(t)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Tag).where(Tag.name == name))
        if existing:
            return _ok(_serialize_tag(existing, 0))
        raise
    db.refresh(t)
    return _ok(_serialize_tag(t, 0))


@router.patch("/tags/{tag_id}")
def update_tag(tag_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    t = db.get(Tag, tag_id)
    if t is None:
        raise HTTPException(404, "tag not found")
    name = payload.get("name")
    color = payload.get("color")
    if name is not None:
        name = name.strip()
        if not name:
            raise HTTPException(400, "name cannot be empty")
        t.name = name[:64]
    if color is not None and color in PALETTE:
        t.color = color
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "name already exists")
    return _ok(_serialize_tag(t, 0))


@router.delete("/tags/{tag_id}")
def delete_tag(tag_id: int, db: Session = Depends(get_db)):
    t = db.get(Tag, tag_id)
    if t is None:
        raise HTTPException(404, "tag not found")
    db.query(MailTag).filter(MailTag.tag_id == tag_id).delete(synchronize_session=False)
    db.delete(t)
    db.commit()
    return _ok({"deleted": tag_id})


@router.get("/mails/{mail_id}/tags")
def get_mail_tags(mail_id: str, db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None:
        raise HTTPException(404, "mail not found")
    rows = db.execute(
        select(Tag).join(MailTag, MailTag.tag_id == Tag.id).where(MailTag.mail_id == mail_id).order_by(Tag.name)
    ).scalars().all()
    return _ok([_serialize_tag(t) for t in rows])


@router.post("/mails/{mail_id}/tags")
def attach_tag(mail_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    m = db.get(Mail, mail_id)
    if m is None:
        raise HTTPException(404, "mail not found")
    tag_id = payload.get("tag_id")
    if tag_id is None:
        raise HTTPException(400, "tag_id required")
    t = db.get(Tag, tag_id)
    if t is None:
        raise HTTPException(404, "tag not found")
    existing = db.scalar(
        select(MailTag).where((MailTag.mail_id == mail_id) & (MailTag.tag_id == tag_id))
    )
    if not existing:
        db.add(MailTag(mail_id=mail_id, tag_id=tag_id))
        db.commit()
    return _ok(_serialize_tag(t))


@router.delete("/mails/{mail_id}/tags/{tag_id}")
def detach_tag(mail_id: str, tag_id: int, db: Session = Depends(get_db)):
    db.query(MailTag).filter(
        MailTag.mail_id == mail_id, MailTag.tag_id == tag_id
    ).delete(synchronize_session=False)
    db.commit()
    return _ok({"detached": tag_id})
