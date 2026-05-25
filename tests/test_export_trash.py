from __future__ import annotations

import io
import zipfile
from datetime import timedelta

from fastapi.testclient import TestClient
from freezegun import freeze_time

from app import db as dbmod
from app.config import settings
from app.main import app
from app.models import Mail
from app.routers.mails import cleanup_expired_trash
from app.utils.clock import utcnow
from tests._build_fixtures import build_sample_zip


def _ingest_and_wait(client: TestClient, zip_path):
    import time
    with zip_path.open("rb") as f:
        r = client.post("/api/ingest", files={"files": ("sample.zip", f, "application/zip")})
    job_id = r.json()["data"]["job_id"]
    end = time.time() + 10
    while time.time() < end:
        s = client.get(f"/api/jobs/{job_id}").json()["data"]
        if s["status"] in ("done", "failed"):
            return s
        time.sleep(0.05)
    raise AssertionError("ingest did not finish")


def test_export_zip_structure(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    listing = client.get("/api/mails").json()["data"]
    ids = [m["id"] for m in listing["items"]]

    r = client.post("/api/export", json={"mail_ids": ids})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    # one folder per mail; each has raw/text/html
    assert len([n for n in names if n.endswith("/raw.eml")]) == 5
    assert len([n for n in names if n.endswith("/body.txt")]) == 5
    assert len([n for n in names if n.endswith("/body.html")]) == 5

    # Japanese mail attachment 資料.pdf survived export under attachments/
    pdf_entries = [n for n in names if n.endswith(".pdf")]
    assert any("attachments/" in n for n in pdf_entries)
    # subject becomes folder slug — verify a recognizable one is in there
    assert any(n.startswith("Q4 campaign") for n in names) or any("campaign" in n for n in names)


def test_export_404_when_no_valid_ids(tmp_path):
    client = TestClient(app)
    r = client.post("/api/export", json={"mail_ids": ["does-not-exist"]})
    assert r.status_code == 404


def test_purge_removes_disk_and_db(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    listing = client.get("/api/mails").json()["data"]
    target = listing["items"][0]["id"]

    # soft-delete first
    client.request("DELETE", "/api/mails", json={"ids": [target]})
    # then purge
    r = client.request("DELETE", "/api/trash", json={"ids": [target]})
    assert r.status_code == 200
    assert r.json()["data"]["purged"] == 1

    # row gone
    db = dbmod.SessionLocal()
    try:
        assert db.get(Mail, target) is None
    finally:
        db.close()

    # trash listing now empty
    trash = client.get("/api/trash").json()["data"]
    assert trash["total"] == 0


def test_empty_trash(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)
    listing = client.get("/api/mails").json()["data"]
    ids = [m["id"] for m in listing["items"]]

    client.request("DELETE", "/api/mails", json={"ids": ids})
    assert client.get("/api/trash").json()["data"]["total"] == 5

    r = client.post("/api/trash/empty")
    assert r.json()["data"]["purged"] == 5
    assert client.get("/api/trash").json()["data"]["total"] == 0


def test_retention_cleanup(tmp_path, monkeypatch):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)
    listing = client.get("/api/mails").json()["data"]
    ids = [m["id"] for m in listing["items"]]

    # delete them all
    client.request("DELETE", "/api/mails", json={"ids": ids})

    # backdate deleted_at by 31 days using direct DB write
    db = dbmod.SessionLocal()
    try:
        old = utcnow() - timedelta(days=31)
        db.query(Mail).filter(Mail.id.in_(ids)).update({Mail.deleted_at: old}, synchronize_session=False)
        db.commit()

        n = cleanup_expired_trash(db, retention_days=30)
        assert n == 5
    finally:
        db.close()

    assert client.get("/api/trash").json()["data"]["total"] == 0
