from __future__ import annotations

import pytest

from app.config import settings
from app.db import init_db


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Per-test isolated SQLite + storage dir + tmp dir.

    Auto-applied to every test. Patches the engine + SessionLocal on the
    `app.db` module so routers/workers (which `from app import db`) see the
    new bindings.
    """
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(settings, "db_path", db_path)
    monkeypatch.setattr(settings, "storage_dir", tmp_path / "storage")
    monkeypatch.setattr(settings, "tmp_dir", tmp_path / "tmp")
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.tmp_dir.mkdir(parents=True, exist_ok=True)

    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from app import db as dbmod

    eng = create_engine(f"sqlite:///{db_path}", future=True, connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _pragma(conn, _):
        c = conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.close()

    monkeypatch.setattr(dbmod, "engine", eng)
    monkeypatch.setattr(dbmod, "SessionLocal", sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True))
    init_db()
    yield
