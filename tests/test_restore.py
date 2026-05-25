from __future__ import annotations

import io
import shutil
import tarfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app import db as dbmod
from app.config import settings
from app.main import app
from app.models import Mail
from tests._build_fixtures import build_sample_zip


def _ingest(client, zip_path):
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


def _grab_backup(client) -> bytes:
    r = client.post("/api/admin/backup")
    assert r.status_code == 200, r.text
    return r.content


def test_restore_replace_round_trip(tmp_path, monkeypatch):
    """Backup → wipe → restore-replace yields the same listing."""
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest(client, zip_path)

    before = client.get("/api/mails").json()["data"]
    assert before["total"] == 5
    backup_blob = _grab_backup(client)

    # wipe
    client.post("/api/admin/reset", json={"confirm": "DELETE"})
    after_wipe = client.get("/api/mails").json()["data"]
    assert after_wipe["total"] == 0

    # restore (no keep_backup so test cleanup is simpler)
    files = {"file": ("backup.tar.gz", backup_blob, "application/gzip")}
    data = {"mode": "replace", "keep_backup": "false"}
    r = client.post("/api/admin/restore", files=files, data=data)
    assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["mode"] == "replace"
    assert body["mails_after"] == 5

    # contents match
    after_restore = client.get("/api/mails").json()["data"]
    assert after_restore["total"] == 5
    subjects_before = sorted(m["subject"] for m in before["items"])
    subjects_after = sorted(m["subject"] for m in after_restore["items"])
    assert subjects_after == subjects_before

    # search still works (FTS rebuilt on init_db / inline)
    found = client.get("/api/mails", params={"q": "财务"}).json()["data"]
    assert found["total"] >= 1


def test_restore_replace_keeps_old_data_as_backup(tmp_path, monkeypatch):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest(client, zip_path)
    backup_blob = _grab_backup(client)

    # restore back into the same db with keep_backup=true; should rename current
    files = {"file": ("backup.tar.gz", backup_blob, "application/gzip")}
    data = {"mode": "replace", "keep_backup": "true"}
    r = client.post("/api/admin/restore", files=files, data=data)
    assert r.status_code == 200
    body = r.json()["data"]
    assert "db" in body["backup_paths"]
    assert "storage" in body["backup_paths"]
    assert Path(body["backup_paths"]["db"]).exists()
    assert Path(body["backup_paths"]["storage"]).exists()

    # cleanup so subsequent tests don't see leftover .bak-* clutter
    shutil.rmtree(body["backup_paths"]["storage"], ignore_errors=True)
    Path(body["backup_paths"]["db"]).unlink(missing_ok=True)


def test_restore_merge_dedupes_by_message_id(tmp_path, monkeypatch):
    """Merge same backup twice → no duplicates."""
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest(client, zip_path)
    backup_blob = _grab_backup(client)

    # delete a couple of mails, leave the rest
    listing = client.get("/api/mails").json()["data"]["items"]
    drop_ids = [listing[0]["id"], listing[1]["id"]]
    client.request("DELETE", "/api/mails", json={"ids": drop_ids})
    # then permanently purge so they're truly gone (not in trash)
    client.request("DELETE", "/api/trash", json={"ids": drop_ids})
    assert client.get("/api/mails").json()["data"]["total"] == 3

    files = {"file": ("backup.tar.gz", backup_blob, "application/gzip")}
    r = client.post("/api/admin/restore", files=files, data={"mode": "merge"})
    assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["mode"] == "merge"
    # backup had 5; current had 3 (the other 2 were purged) → 2 added
    assert body["added_mails"] == 2
    assert body["skipped_mails"] == 3

    after = client.get("/api/mails").json()["data"]
    assert after["total"] == 5

    # Search still works (we re-indexed merged mails)
    found = client.get("/api/mails", params={"q": "财务"}).json()["data"]
    assert found["total"] >= 1


def test_restore_rejects_invalid_archive(tmp_path):
    client = TestClient(app)
    files = {"file": ("garbage.tar.gz", b"not really a tarball", "application/gzip")}
    r = client.post("/api/admin/restore", files=files, data={"mode": "replace"})
    assert r.status_code == 400


def test_restore_rejects_archive_missing_db(tmp_path):
    client = TestClient(app)
    # build a tar.gz that has only storage/, no db
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name="storage/dummy.txt")
        info.size = 5
        tf.addfile(info, io.BytesIO(b"hello"))
    buf.seek(0)

    files = {"file": ("incomplete.tar.gz", buf.getvalue(), "application/gzip")}
    r = client.post("/api/admin/restore", files=files, data={"mode": "replace"})
    assert r.status_code == 400
    body = r.json()
    msg = body.get("detail") or body.get("error", {}).get("message") or ""
    assert ".db" in msg or "db file" in msg
