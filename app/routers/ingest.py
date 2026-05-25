from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from app.config import settings
from app import db as dbmod
from app.events import registry as events
from app.models import IngestJob
from app.utils.hashing import short_id
from app.workers.ingest_worker import run_ingest_job


log = logging.getLogger("ingest_router")
router = APIRouter(prefix="/api", tags=["ingest"])


def _ok(data) -> JSONResponse:
    return JSONResponse({"ok": True, "data": data})


@router.post("/ingest")
async def ingest(background: BackgroundTasks, files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(400, "no files uploaded")

    job_id = short_id(16)
    job_tmp = settings.tmp_dir / job_id
    job_tmp.mkdir(parents=True, exist_ok=True)

    uploaded: list[tuple[str, Path]] = []
    total_bytes = 0
    for f in files:
        # write to tmp/{job_id}/{safe_name}
        safe = (f.filename or "upload").replace("/", "_").replace("\\", "_")
        dst = job_tmp / safe
        # ensure unique
        idx = 1
        while dst.exists():
            dst = job_tmp / f"{idx}_{safe}"
            idx += 1
        with dst.open("wb") as out:
            while True:
                chunk = await f.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                total_bytes += len(chunk)
                if total_bytes > settings.max_archive_bytes:
                    out.close()
                    shutil.rmtree(job_tmp, ignore_errors=True)
                    raise HTTPException(413, "uploaded size exceeds limit")
        uploaded.append((f.filename or safe, dst))

    db = dbmod.SessionLocal()
    try:
        job = IngestJob(id=job_id, status="pending", total=0)
        db.add(job)
        db.commit()
    finally:
        db.close()

    # pre-create the bus so SSE subscribers connecting before the worker starts get queued events
    events.get_or_create(job_id)
    background.add_task(run_ingest_job, job_id, uploaded)
    return _ok({"job_id": job_id})


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str):
    db = dbmod.SessionLocal()
    try:
        job = db.get(IngestJob, job_id)
    finally:
        db.close()
    if job is None:
        raise HTTPException(404, "job not found")

    bus = events.get_or_create(job_id)

    async def gen():
        async for ev in bus.subscribe():
            yield {"event": ev.type, "data": ev.to_sse()}

    return EventSourceResponse(gen())


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    db = dbmod.SessionLocal()
    try:
        job = db.get(IngestJob, job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        errors = []
        if job.error_log:
            try:
                errors = json.loads(job.error_log)
            except json.JSONDecodeError:
                errors = [{"file": "?", "reason": job.error_log}]
        return _ok({
            "id": job.id,
            "status": job.status,
            "total": job.total,
            "parsed": job.parsed,
            "failed": job.failed,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "errors": errors,
        })
    finally:
        db.close()
