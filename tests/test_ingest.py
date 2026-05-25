from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from tests._build_fixtures import build_sample_zip


def _wait_done(client: TestClient, job_id: str, timeout: float = 10) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        r = client.get(f"/api/jobs/{job_id}")
        body = r.json()["data"]
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s")


def test_ingest_zip_to_list(tmp_path):
    zip_path = build_sample_zip(tmp_path / "sample.zip")
    client = TestClient(app)
    with zip_path.open("rb") as f:
        r = client.post("/api/ingest", files={"files": ("sample.zip", f, "application/zip")})
    assert r.status_code == 200, r.text
    job_id = r.json()["data"]["job_id"]

    result = _wait_done(client, job_id)
    assert result["status"] == "done"
    assert result["parsed"] == 5
    assert result["failed"] == 0

    listing = client.get("/api/mails").json()["data"]
    assert listing["total"] == 5
    subjects = {m["subject"] for m in listing["items"]}
    assert "【季度报告】Q3 财务数据" in subjects
    assert "会議の資料について" in subjects


def test_ingest_idempotent(tmp_path):
    zip_path = build_sample_zip(tmp_path / "sample.zip")
    client = TestClient(app)
    for _ in range(2):
        with zip_path.open("rb") as f:
            r = client.post("/api/ingest", files={"files": ("sample.zip", f, "application/zip")})
        assert r.status_code == 200
        job_id = r.json()["data"]["job_id"]
        _wait_done(client, job_id)
    listing = client.get("/api/mails").json()["data"]
    assert listing["total"] == 5  # second upload didn't duplicate


def test_mail_detail_endpoint(tmp_path):
    zip_path = build_sample_zip(tmp_path / "sample.zip")
    client = TestClient(app)
    with zip_path.open("rb") as f:
        r = client.post("/api/ingest", files={"files": ("sample.zip", f, "application/zip")})
    job_id = r.json()["data"]["job_id"]
    _wait_done(client, job_id)

    listing = client.get("/api/mails").json()["data"]
    item = next(m for m in listing["items"] if m["subject"] == "会議の資料について")
    detail = client.get(f"/api/mails/{item['id']}").json()["data"]
    assert detail["subject"] == "会議の資料について"
    assert len(detail["attachments"]) == 1
    assert detail["attachments"][0]["filename"] == "資料.pdf"

    # raw eml + body endpoints respond
    body = client.get(f"/api/mails/{item['id']}/body.txt")
    assert body.status_code == 200
    assert "資料" in body.text

    raw = client.get(f"/api/mails/{item['id']}/raw.eml")
    assert raw.status_code == 200
    assert raw.headers["content-type"].startswith("message/rfc822")

    # attachment download
    att = client.get(f"/api/attachments/{detail['attachments'][0]['id']}")
    assert att.status_code == 200
    assert "filename*=UTF-8" in att.headers.get("content-disposition", "")
