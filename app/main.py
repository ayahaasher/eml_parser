from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app import db as dbmod
from app.db import init_db
from app.events import registry as events_registry
from app.routers import admin, attachments, export, ingest, mails, tags


log = logging.getLogger("main")


async def _trash_cleanup_loop():
    """Run trash retention cleanup every 6 hours."""
    while True:
        try:
            await asyncio.sleep(6 * 3600)
            db = dbmod.SessionLocal()
            try:
                n = mails.cleanup_expired_trash(db)
                if n:
                    log.info("trash cleanup: purged %d mails older than %d days", n, settings.trash_retention_days)
            finally:
                db.close()
        except asyncio.CancelledError:
            break
        except Exception as e:  # noqa: BLE001
            log.exception("trash cleanup error: %s", e)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    events_registry.attach_loop(asyncio.get_running_loop())
    task = asyncio.create_task(_trash_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="EML Parser", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest.router)
app.include_router(mails.router)
app.include_router(attachments.router)
app.include_router(export.router)
app.include_router(tags.router)
app.include_router(admin.router)


@app.get("/api/healthz")
def healthz() -> dict:
    return {"ok": True, "data": {"status": "healthy", "version": "0.1.0"}}
