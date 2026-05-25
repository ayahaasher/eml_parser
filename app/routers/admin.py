from __future__ import annotations

import json
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app import db as dbmod
from app.db import get_db, init_db
from app.models import Attachment, IngestJob, Mail, MailTag, Setting, Tag
from app.services import runtime_config as rc
from app.services.indexer import index_mail


router = APIRouter(prefix="/api", tags=["settings"])


def _ok(data):
    return JSONResponse({"ok": True, "data": data})


def _disk_used(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


# ----- stats / about -----
@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    total_mails = db.scalar(select(func.count()).select_from(Mail).where(Mail.deleted_at.is_(None))) or 0
    trashed = db.scalar(select(func.count()).select_from(Mail).where(Mail.deleted_at.is_not(None))) or 0
    total_atts = db.scalar(select(func.count()).select_from(Attachment)) or 0
    inline_atts = db.scalar(select(func.count()).select_from(Attachment).where(Attachment.is_inline.is_(True))) or 0
    total_tags = db.scalar(select(func.count()).select_from(Tag)) or 0
    total_jobs = db.scalar(select(func.count()).select_from(IngestJob)) or 0
    sum_size = db.scalar(select(func.coalesce(func.sum(Mail.size_bytes), 0))) or 0

    return _ok({
        "mail_count": int(total_mails),
        "trash_count": int(trashed),
        "attachment_count": int(total_atts),
        "inline_attachment_count": int(inline_atts),
        "tag_count": int(total_tags),
        "ingest_job_count": int(total_jobs),
        "raw_bytes_sum": int(sum_size),
        "disk_used_bytes": _disk_used(settings.storage_dir),
        "trash_retention_days": rc.get_int(db, "trash_retention_days", settings.trash_retention_days),
        "storage_dir": str(settings.storage_dir),
        "tmp_dir": str(settings.tmp_dir),
        "db_path": str(settings.db_path),
        "version": "0.1.0",
    })


# ----- runtime config -----
@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    raw = rc.all_settings(db)
    try:
        trusted = json.loads(raw.get("trusted_image_domains", "[]"))
        if not isinstance(trusted, list):
            trusted = []
    except (TypeError, ValueError):
        trusted = []
    try:
        retention = int(raw.get("trash_retention_days", "30"))
    except (TypeError, ValueError):
        retention = 30
    return _ok({
        "trash_retention_days": retention,
        "trusted_image_domains": trusted,
        # boot-time limits (read-only display)
        "max_archive_bytes": settings.max_archive_bytes,
        "max_files": settings.max_files,
        "max_single_file_bytes": settings.max_single_file_bytes,
        "max_depth": settings.max_depth,
    })


@router.patch("/settings")
def update_settings(payload: dict = Body(...), db: Session = Depends(get_db)):
    if "trash_retention_days" in payload:
        v = payload["trash_retention_days"]
        if not isinstance(v, int) or v < 0 or v > 3650:
            raise HTTPException(400, "trash_retention_days must be 0..3650 (0 = never)")
        rc.set_value(db, "trash_retention_days", str(v))
    if "trusted_image_domains" in payload:
        v = payload["trusted_image_domains"]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise HTTPException(400, "trusted_image_domains must be string[]")
        # normalize: lowercase + strip
        cleaned = sorted({d.strip().lower().lstrip("https://").lstrip("http://").rstrip("/") for d in v if d.strip()})
        rc.set_value(db, "trusted_image_domains", json.dumps(cleaned))
    db.commit()
    return get_settings(db)


# ----- maintenance: rebuild FTS -----
@router.post("/admin/rebuild-index")
def rebuild_index(db: Session = Depends(get_db)):
    db.execute(text("DELETE FROM mail_fts"))
    rows = db.query(Mail).filter(Mail.deleted_at.is_(None)).all()
    n = 0
    for m in rows:
        body_text = ""
        if m.body_text_path:
            p = settings.storage_dir / m.body_text_path
            if p.is_file():
                try:
                    body_text = p.read_text(encoding="utf-8")
                except OSError:
                    body_text = ""
        index_mail(db, m, body_text)
        n += 1
    db.commit()
    return _ok({"reindexed": n})


# ----- backup: tar.gz of storage + db -----
@router.post("/admin/backup")
def backup(db: Session = Depends(get_db)):
    """Create a tar.gz containing the SQLite DB + entire storage/.

    Stream the file back as a download. We build it in tmp/ then send via
    FileResponse so streaming is correct and memory-bounded.
    """
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    out_name = f"eml-parser-backup-{ts}.tar.gz"
    out_path = settings.tmp_dir / out_name
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # checkpoint WAL so the .db file reflects current state
    try:
        db.execute(text("PRAGMA wal_checkpoint(FULL)"))
        db.commit()
    except Exception:  # noqa: BLE001
        pass

    with tarfile.open(out_path, "w:gz") as tf:
        if settings.db_path.exists():
            tf.add(settings.db_path, arcname=settings.db_path.name)
        if settings.storage_dir.exists():
            tf.add(settings.storage_dir, arcname="storage")

    return FileResponse(
        out_path,
        media_type="application/gzip",
        filename=out_name,
        headers={"Content-Disposition": f'attachment; filename="{out_name}"'},
    )


# ----- danger zone: wipe everything -----
@router.post("/admin/reset")
def reset_all(payload: dict = Body(...), db: Session = Depends(get_db)):
    if payload.get("confirm") != "DELETE":
        raise HTTPException(400, "confirm must equal 'DELETE'")

    db.query(MailTag).delete(synchronize_session=False)
    db.query(Tag).delete(synchronize_session=False)
    db.query(Attachment).delete(synchronize_session=False)
    db.query(Mail).delete(synchronize_session=False)
    db.query(IngestJob).delete(synchronize_session=False)
    db.query(Setting).delete(synchronize_session=False)
    db.execute(text("DELETE FROM mail_fts"))
    db.commit()

    for d in (settings.storage_dir, settings.tmp_dir):
        if d.exists():
            for child in d.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
                except OSError:
                    pass

    return _ok({"reset": True})


# ----- restore from backup tar.gz -----
def _safe_extract(tf: tarfile.TarFile, dst: Path) -> None:
    """Path-traversal-safe tar extract (CVE-2007-4559 mitigation)."""
    dst_resolved = dst.resolve()
    for m in tf.getmembers():
        target = (dst / m.name).resolve()
        if dst_resolved not in target.parents and target != dst_resolved:
            raise HTTPException(400, f"unsafe path in archive: {m.name}")
    tf.extractall(dst)


def _validate_restore_archive(work: Path) -> tuple[Path, Path]:
    """Locate db file + storage tree inside an extracted backup. Raise on bad layout."""
    # db can be at root or one level deep (depending on tar layout)
    candidates = list(work.glob("*.db")) + list(work.glob("*/*.db"))
    db_files = [p for p in candidates if p.is_file()]
    if not db_files:
        raise HTTPException(400, "backup missing .db file")
    db_file = db_files[0]

    storage_candidates = list(work.glob("storage")) + list(work.glob("*/storage"))
    storage_dirs = [p for p in storage_candidates if p.is_dir()]
    if not storage_dirs:
        raise HTTPException(400, "backup missing storage/ directory")
    storage_dir = storage_dirs[0]

    # Sanity check the db schema
    try:
        con = sqlite3.connect(str(db_file))
        cur = con.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {r[0] for r in cur.fetchall()}
        con.close()
    except sqlite3.DatabaseError as e:
        raise HTTPException(400, f"backup db unreadable: {e}")
    required = {"mail", "attachment", "ingest_job", "tag", "mail_tag"}
    missing = required - tables
    if missing:
        raise HTTPException(400, f"backup db missing tables: {sorted(missing)}")

    return db_file, storage_dir


def _rebind_engine() -> None:
    """Re-create the global engine + SessionLocal binding after we've replaced
    the on-disk db file. New connections will then see the new file."""
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    try:
        dbmod.engine.dispose()
    except Exception:  # noqa: BLE001
        pass

    new_engine = create_engine(
        f"sqlite:///{settings.db_path}",
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(new_engine, "connect")
    def _pragma(conn, _):
        c = conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA synchronous=NORMAL")
        c.close()

    dbmod.engine = new_engine
    dbmod.SessionLocal = sessionmaker(bind=new_engine, autoflush=False, autocommit=False, future=True)


@router.post("/admin/restore")
async def restore_backup(
    file: UploadFile = File(...),
    mode: str = Form("replace"),
    keep_backup: str = Form("true"),
):
    """Restore from a tar.gz produced by /api/admin/backup.

    mode=replace: wipe current db + storage, then drop in backup contents
    mode=merge: insert backup mails/attachments/tags into current db, copy
                missing storage files; existing rows kept (message_id unique)
    keep_backup=true: rename current db/storage to .bak-{ts} before replace
                     (default; gives a manual rollback path)
    """
    if mode not in ("replace", "merge"):
        raise HTTPException(400, f"unknown mode: {mode}")
    keep = str(keep_backup).lower() in ("1", "true", "yes")

    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    tmp_root = settings.tmp_dir / f"restore-{ts}"
    tmp_root.mkdir(parents=True, exist_ok=True)
    tar_path = tmp_root / "incoming.tar.gz"

    # 1. Stream upload to disk
    with tar_path.open("wb") as out:
        while True:
            chunk = await file.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)

    # 2. Validate
    if not tarfile.is_tarfile(tar_path):
        shutil.rmtree(tmp_root, ignore_errors=True)
        raise HTTPException(400, "not a valid tar.gz file")

    extracted = tmp_root / "extracted"
    extracted.mkdir(exist_ok=True)
    try:
        with tarfile.open(tar_path, "r:gz") as tf:
            _safe_extract(tf, extracted)
    except tarfile.TarError as e:
        shutil.rmtree(tmp_root, ignore_errors=True)
        raise HTTPException(400, f"failed to extract: {e}")

    src_db, src_storage = _validate_restore_archive(extracted)

    # 3. Apply
    if mode == "replace":
        result = _restore_replace(src_db, src_storage, ts, keep)
    else:
        result = _restore_merge(src_db, src_storage)

    # 4. Cleanup the working dir (kept .bak-* live elsewhere)
    shutil.rmtree(tmp_root, ignore_errors=True)
    return _ok(result)


def _restore_replace(src_db: Path, src_storage: Path, ts: str, keep_backup: bool) -> dict:
    backup_paths: dict[str, str] = {}
    storage_root = settings.storage_dir
    db_path = settings.db_path

    # close all open connections so we can move the .db file
    try:
        dbmod.engine.dispose()
    except Exception:  # noqa: BLE001
        pass

    # Move current db + storage out of the way (or remove)
    if db_path.exists():
        if keep_backup:
            backup_db = db_path.with_name(db_path.name + f".bak-{ts}")
            db_path.replace(backup_db)
            backup_paths["db"] = str(backup_db)
            # also stash WAL/SHM siblings if present
            for suffix in ("-shm", "-wal"):
                sib = db_path.with_name(db_path.name + suffix)
                if sib.exists():
                    sib.replace(sib.with_name(sib.name + f".bak-{ts}"))
        else:
            db_path.unlink(missing_ok=True)
            for suffix in ("-shm", "-wal"):
                db_path.with_name(db_path.name + suffix).unlink(missing_ok=True)

    if storage_root.exists():
        if keep_backup:
            backup_storage = storage_root.with_name(storage_root.name + f".bak-{ts}")
            storage_root.replace(backup_storage)
            backup_paths["storage"] = str(backup_storage)
        else:
            shutil.rmtree(storage_root, ignore_errors=True)

    # Copy backup payload into place
    db_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_db, db_path)
    storage_root.mkdir(parents=True, exist_ok=True)
    # copytree wants the dst not to exist
    shutil.rmtree(storage_root, ignore_errors=True)
    shutil.copytree(src_storage, storage_root)

    # Re-init engine and verify schema
    _rebind_engine()
    init_db()  # idempotent; ensures FTS table exists if missing

    # Count what we got
    db = dbmod.SessionLocal()
    try:
        n_mails = db.scalar(select(func.count()).select_from(Mail)) or 0
        n_atts = db.scalar(select(func.count()).select_from(Attachment)) or 0
    finally:
        db.close()

    return {
        "mode": "replace",
        "mails_after": int(n_mails),
        "attachments_after": int(n_atts),
        "backup_paths": backup_paths,
    }


def _restore_merge(src_db: Path, src_storage: Path) -> dict:
    """Insert non-conflicting mails/attachments/tags from backup into current db.

    Conflict semantics:
      - mail.message_id unique → existing row wins, backup row skipped
      - tag.name unique → existing row wins; tag id is remapped via name lookup
      - attachment is part of a mail → only added when its mail was added
      - storage files: only copied for *newly added* mails (no clobber)
    """
    db = dbmod.SessionLocal()
    added_mails = 0
    added_atts = 0
    added_tags = 0
    skipped_mails = 0

    try:
        # ATTACH backup db read-only
        db.execute(text(f"ATTACH DATABASE :p AS bak"), {"p": str(src_db)})

        # Build mapping of message_id -> existing mail.id (if any)
        existing = {row[0] for row in db.execute(text("SELECT message_id FROM mail")).all()}

        # Iterate backup mails
        bak_mails = db.execute(
            text(
                "SELECT id, job_id, source_archive, eml_path, message_id, subject, "
                "from_addr, from_name, to_addrs_json, cc_addrs_json, bcc_addrs_json, "
                "date_utc, has_attachments, size_bytes, body_text_path, body_html_path, "
                "raw_eml_path, created_at, deleted_at FROM bak.mail"
            )
        ).all()

        for r in bak_mails:
            (mid, job_id, source_archive, eml_path, message_id, subject, from_addr, from_name,
             to_json, cc_json, bcc_json, date_utc, has_atts, size_bytes,
             body_text_path, body_html_path, raw_eml_path, created_at, deleted_at) = r
            if message_id in existing:
                skipped_mails += 1
                continue

            db.execute(
                text(
                    "INSERT INTO mail (id, job_id, source_archive, eml_path, message_id, subject, "
                    "from_addr, from_name, to_addrs_json, cc_addrs_json, bcc_addrs_json, "
                    "date_utc, has_attachments, size_bytes, body_text_path, body_html_path, "
                    "raw_eml_path, created_at, deleted_at) VALUES "
                    "(:id, :job_id, :source_archive, :eml_path, :message_id, :subject, "
                    ":from_addr, :from_name, :to_json, :cc_json, :bcc_json, "
                    ":date_utc, :has_atts, :size_bytes, :body_text_path, :body_html_path, "
                    ":raw_eml_path, :created_at, :deleted_at)"
                ),
                dict(
                    id=mid, job_id=None, source_archive=source_archive, eml_path=eml_path,
                    message_id=message_id, subject=subject, from_addr=from_addr,
                    from_name=from_name, to_json=to_json, cc_json=cc_json, bcc_json=bcc_json,
                    date_utc=date_utc, has_atts=has_atts, size_bytes=size_bytes,
                    body_text_path=body_text_path, body_html_path=body_html_path,
                    raw_eml_path=raw_eml_path, created_at=created_at, deleted_at=deleted_at,
                ),
            )
            added_mails += 1
            existing.add(message_id)

            # Copy attachments rows
            atts = db.execute(
                text(
                    "SELECT id, mail_id, filename, content_type, size_bytes, sha256, "
                    "disk_path, is_inline, content_id FROM bak.attachment WHERE mail_id = :mid"
                ),
                {"mid": mid},
            ).all()
            for a in atts:
                db.execute(
                    text(
                        "INSERT INTO attachment (id, mail_id, filename, content_type, size_bytes, "
                        "sha256, disk_path, is_inline, content_id) VALUES "
                        "(:id, :mail_id, :filename, :content_type, :size_bytes, :sha256, "
                        ":disk_path, :is_inline, :content_id)"
                    ),
                    dict(
                        id=a[0], mail_id=a[1], filename=a[2], content_type=a[3],
                        size_bytes=a[4], sha256=a[5], disk_path=a[6],
                        is_inline=a[7], content_id=a[8],
                    ),
                )
                added_atts += 1

            # Copy on-disk files for this mail (raw, text, html, att/*)
            for rel in (raw_eml_path, body_text_path, body_html_path):
                if rel:
                    src = src_storage / rel
                    dst = settings.storage_dir / rel
                    if src.is_file() and not dst.exists():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
            # attachments dir: copy whole dir if mail's storage folder didn't exist
            if raw_eml_path:
                src_dir = (src_storage / raw_eml_path).parent
                dst_dir = (settings.storage_dir / raw_eml_path).parent
                src_att = src_dir / "att"
                dst_att = dst_dir / "att"
                if src_att.is_dir():
                    dst_att.mkdir(parents=True, exist_ok=True)
                    for f in src_att.iterdir():
                        if f.is_file() and not (dst_att / f.name).exists():
                            shutil.copy2(f, dst_att / f.name)

            # FTS index for the new mail
            body_text = ""
            if body_text_path:
                p = settings.storage_dir / body_text_path
                if p.is_file():
                    try:
                        body_text = p.read_text(encoding="utf-8")
                    except OSError:
                        body_text = ""
            m = db.get(Mail, mid)
            if m is not None:
                index_mail(db, m, body_text)

        # Tags: import by name (idempotent); remap mail_tag rows
        existing_tags = {row[1]: row[0] for row in db.execute(text("SELECT id, name FROM tag")).all()}
        bak_tags = db.execute(text("SELECT id, name, color FROM bak.tag")).all()
        tag_remap: dict[int, int] = {}
        for old_id, name, color in bak_tags:
            if name in existing_tags:
                tag_remap[old_id] = existing_tags[name]
            else:
                cur = db.execute(
                    text("INSERT INTO tag (name, color) VALUES (:n, :c)"),
                    {"n": name, "c": color or "sky"},
                )
                new_id = cur.lastrowid
                if new_id is not None:
                    tag_remap[old_id] = int(new_id)
                    existing_tags[name] = int(new_id)
                    added_tags += 1

        # mail_tag: only re-link if both ends exist
        bak_links = db.execute(text("SELECT mail_id, tag_id FROM bak.mail_tag")).all()
        for mid, old_tid in bak_links:
            new_tid = tag_remap.get(old_tid)
            if new_tid is None:
                continue
            # check that mail exists in current db
            exists = db.execute(text("SELECT 1 FROM mail WHERE id = :id"), {"id": mid}).first()
            if not exists:
                continue
            try:
                db.execute(
                    text("INSERT OR IGNORE INTO mail_tag (mail_id, tag_id) VALUES (:m, :t)"),
                    {"m": mid, "t": new_tid},
                )
            except Exception:  # noqa: BLE001
                pass

        db.commit()
        db.execute(text("DETACH DATABASE bak"))
        db.commit()
    finally:
        db.close()

    return {
        "mode": "merge",
        "added_mails": added_mails,
        "skipped_mails": skipped_mails,
        "added_attachments": added_atts,
        "added_tags": added_tags,
    }
