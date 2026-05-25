from __future__ import annotations

import gzip
import io
import time
import zipfile

from fastapi.testclient import TestClient

from app.main import app
from tests._build_fixtures import (
    _eml_html_inline,
    _eml_japanese_attached,
    _eml_simple_zh,
)


def _wait_done(client: TestClient, job_id: str, timeout: float = 10) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        body = client.get(f"/api/jobs/{job_id}").json()["data"]
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_multi_file_upload_one_job(tmp_path):
    """Upload three different archives at once → all parsed under one job."""
    z1 = tmp_path / "first.zip"
    with zipfile.ZipFile(z1, "w") as z:
        z.writestr("a.eml", _eml_simple_zh())

    z2 = tmp_path / "second.zip"
    with zipfile.ZipFile(z2, "w") as z:
        z.writestr("b.eml", _eml_html_inline())

    gz3 = tmp_path / "lone.eml.gz"
    gz3.write_bytes(gzip.compress(_eml_japanese_attached()))

    client = TestClient(app)
    files = [
        ("files", ("first.zip", z1.open("rb"), "application/zip")),
        ("files", ("second.zip", z2.open("rb"), "application/zip")),
        ("files", ("lone.eml.gz", gz3.open("rb"), "application/gzip")),
    ]
    r = client.post("/api/ingest", files=files)
    assert r.status_code == 200, r.text
    job_id = r.json()["data"]["job_id"]
    result = _wait_done(client, job_id)
    assert result["parsed"] == 3
    assert result["failed"] == 0

    listing = client.get("/api/mails").json()["data"]
    subjects = {m["subject"] for m in listing["items"]}
    assert "【季度报告】Q3 财务数据" in subjects
    assert "Q4 campaign — draft v0.3" in subjects
    assert "会議の資料について" in subjects
