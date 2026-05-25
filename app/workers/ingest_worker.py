from __future__ import annotations

import logging
import shutil
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app import db as dbmod
from app.events import registry as events
from app.models import DomainOrg, IngestJob
from app.services.extractor import (
    ExtractError,
    extract_recursive,
    find_eml_files,
    is_archive,
)
from app.services.extractor import _looks_like_rfc822  # internal sniff helper, reused here
from app.services.orgs import extract_domain, resolve_domains_batch
from app.services.parser import ParseError, parse_eml_bytes
from app.services.storage import store_mail, store_raw_eml
from app.utils.clock import utcnow


log = logging.getLogger("ingest")


def _process_eml(db, eml_path: Path, job_id: str, source_archive: str | None) -> tuple[bool, str | None, str | None, set[str]]:
    """Returns (ok, error_reason, mail_id_if_ok, domains)."""
    raw = eml_path.read_bytes()
    try:
        parsed = parse_eml_bytes(raw)
    except ParseError as e:
        return False, str(e), None, set()
    mail, _ = store_mail(
        db,
        parsed,
        job_id=job_id,
        source_archive=source_archive,
        source_eml_relpath=eml_path.name,
    )
    store_raw_eml(mail.id, when=parsed.date_utc, raw_bytes=raw)
    domains: set[str] = set()
    for addr in [parsed.from_addr] + parsed.to_addrs + parsed.cc_addrs:
        d = extract_domain(addr)
        if d:
            domains.add(d)
    return True, None, mail.id, domains


def run_ingest_job(job_id: str, uploaded: list[tuple[str, Path]]) -> None:
    db = dbmod.SessionLocal()
    work_root = settings.tmp_dir / job_id / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    bus = events.get_or_create(job_id)
    errors: list[dict] = []
    eml_files: list[tuple[Path, str | None]] = []
    started = utcnow()

    try:
        job = db.get(IngestJob, job_id)
        if job is None:
            log.error("job %s not found", job_id)
            return
        job.status = "running"
        job.started_at = started
        db.commit()
        bus.publish("phase", phase="extract")

        # 1. Expand archives, collect .eml file list
        for orig_name, path in uploaded:
            if not path.exists():
                errors.append({"file": orig_name, "reason": "missing on disk"})
                continue
            if path.suffix.lower() == ".eml":
                eml_files.append((path, None))
                continue
            if is_archive(path.name):
                ext_dir = work_root / path.stem
                bus.publish("file", action="extracting", path=orig_name, size=path.stat().st_size)
                try:
                    stats = extract_recursive(path, ext_dir)
                    bus.publish(
                        "file",
                        action="extracted",
                        path=orig_name,
                        files=stats.file_count,
                        archives=stats.archives_seen,
                    )
                except ExtractError as e:
                    errors.append({"file": orig_name, "reason": f"extract failed: {e}"})
                    bus.publish("file", action="failed", path=orig_name, reason=str(e))
                    continue
                for eml in find_eml_files(ext_dir):
                    eml_files.append((eml, orig_name))
                continue
            # No-extension or .txt files: try content-sniffing as an email
            if _looks_like_rfc822(path):
                eml_files.append((path, None))
                continue
            errors.append({"file": orig_name, "reason": "unsupported file type"})
            bus.publish("file", action="failed", path=orig_name, reason="unsupported file type")

        job.total = len(eml_files)
        db.commit()
        bus.publish("phase", phase="parse")
        bus.publish("progress", parsed=0, failed=0, total=job.total)

        # 2. Collect unique domains for background org resolution
        all_domains: set[str] = set()

        # 3. Parse + store each .eml
        for eml_path, src in eml_files:
            rel = (
                str(eml_path.relative_to(work_root))
                if eml_path.is_relative_to(work_root)
                else eml_path.name
            )
            bus.publish("file", action="parsing", path=rel, size=eml_path.stat().st_size)
            ok, err, mail_id, domains = _process_eml(db, eml_path, job_id, src)
            if ok:
                job.parsed += 1
                all_domains.update(domains)
                bus.publish("file", action="parsed", path=rel, mail_id=mail_id)
            else:
                job.failed += 1
                errors.append({"file": rel, "reason": err or "unknown"})
                bus.publish("file", action="failed", path=rel, reason=err or "unknown")
            db.commit()
            bus.publish("progress", parsed=job.parsed, failed=job.failed, total=job.total)

        # 4. Seed domain_org cache for background resolution
        if all_domains:
            rows = db.execute(
                select(DomainOrg.domain).where(DomainOrg.domain.in_(all_domains))
            ).all()
            existing = {r[0] for r in rows}
            for d in all_domains - existing:
                db.add(DomainOrg(domain=d))
            db.commit()

        job.status = "done"
        job.finished_at = utcnow()
        if errors:
            import json as _json
            job.error_log = _json.dumps(errors, ensure_ascii=False)
        db.commit()

        duration_ms = int((job.finished_at - started).total_seconds() * 1000)
        bus.publish(
            "done",
            ok=(job.failed == 0),
            parsed=job.parsed,
            failed=job.failed,
            total=job.total,
            duration_ms=duration_ms,
        )
        log.info("job %s done: parsed=%d failed=%d", job_id, job.parsed, job.failed)

        # 5. Kick off background domain-to-org resolution
        unresolved = db.execute(
            select(DomainOrg.domain).where(DomainOrg.org_name.is_(None))
        ).all()
        if unresolved:
            domain_list = [r[0] for r in unresolved]
            t = threading.Thread(
                target=resolve_domains_batch,
                args=(domain_list,),
                daemon=True,
            )
            t.start()

    except Exception as e:  # noqa: BLE001
        log.exception("job %s crashed: %s", job_id, e)
        job = db.get(IngestJob, job_id)
        if job is not None:
            job.status = "failed"
            job.finished_at = utcnow()
            job.error_log = (job.error_log or "") + f"\nfatal: {e}"
            db.commit()
        bus.publish("done", ok=False, parsed=0, failed=0, total=0, duration_ms=0, error=str(e))
    finally:
        db.close()
        try:
            shutil.rmtree(work_root, ignore_errors=True)
        except OSError:
            pass
