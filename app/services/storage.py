from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Attachment, Mail
from app.services.indexer import index_mail
from app.services.parser import ParsedMail
from app.utils.hashing import sha256_bytes, short_id
from app.utils.clock import utcnow
from app.utils.paths import mail_storage_dir, safe_filename


def _rel(p: Path) -> str:
    """Return path relative to the storage root, as posix string."""
    try:
        return p.relative_to(settings.storage_dir).as_posix()
    except ValueError:
        return p.as_posix()


def store_mail(
    db: Session,
    parsed: ParsedMail,
    job_id: str | None = None,
    source_archive: str | None = None,
    source_eml_relpath: str | None = None,
) -> tuple[Mail, bool]:
    """Persist ParsedMail. Idempotent on `message_id` — returns (mail, created)."""
    existing = db.query(Mail).filter(Mail.message_id == parsed.message_id).one_or_none()
    if existing is not None:
        return existing, False

    mail_id = short_id(16)
    storage = mail_storage_dir(mail_id, when=parsed.date_utc or utcnow())
    raw_path = storage / "raw.eml"
    text_path = storage / "body.txt"
    html_path = storage / "body.html"
    att_dir = storage / "att"
    att_dir.mkdir(parents=True, exist_ok=True)

    # Write bodies
    text_path.write_text(parsed.body_text or "", encoding="utf-8")
    html_path.write_text(parsed.body_html or "", encoding="utf-8")

    # Persist attachments
    attachments: list[Attachment] = []
    for att in parsed.attachments:
        sha = sha256_bytes(att.data)
        fn = safe_filename(att.filename)
        # avoid collisions with multiple files of the same name
        target = att_dir / fn
        if target.exists():
            target = att_dir / f"{sha[:8]}_{fn}"
        target.write_bytes(att.data)
        attachments.append(
            Attachment(
                id=short_id(16),
                mail_id=mail_id,
                filename=fn,
                content_type=att.content_type,
                size_bytes=len(att.data),
                sha256=sha,
                disk_path=_rel(target),
                is_inline=att.is_inline,
                content_id=att.content_id,
            )
        )

    mail = Mail(
        id=mail_id,
        job_id=job_id,
        source_archive=source_archive,
        eml_path=source_eml_relpath,
        message_id=parsed.message_id,
        subject=parsed.subject,
        from_addr=parsed.from_addr,
        from_name=parsed.from_name,
        to_addrs_json=parsed.to_addrs,
        cc_addrs_json=parsed.cc_addrs,
        bcc_addrs_json=parsed.bcc_addrs,
        date_utc=parsed.date_utc,
        has_attachments=any(not a.is_inline for a in parsed.attachments),
        size_bytes=parsed.raw_size,
        body_text_path=_rel(text_path),
        body_html_path=_rel(html_path),
        raw_eml_path=_rel(raw_path),
    )
    db.add(mail)
    for a in attachments:
        db.add(a)

    meta = {
        "message_id": parsed.message_id,
        "subject": parsed.subject,
        "from": parsed.from_addr,
        "to": parsed.to_addrs,
        "date": parsed.date_utc.isoformat() if parsed.date_utc else None,
    }
    (storage / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    db.flush()
    index_mail(db, mail, parsed.body_text or "")
    return mail, True


def store_raw_eml(mail_id: str, when: datetime | None, raw_bytes: bytes) -> Path:
    storage = mail_storage_dir(mail_id, when=when or utcnow())
    raw_path = storage / "raw.eml"
    raw_path.write_bytes(raw_bytes)
    return raw_path
