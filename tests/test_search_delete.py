from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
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


def test_search_finds_chinese_subject(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    r = client.get("/api/mails", params={"q": "财务"}).json()["data"]
    assert r["total"] >= 1
    assert any("财务" in it["subject"] for it in r["items"])


def test_search_finds_japanese_subject(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    r = client.get("/api/mails", params={"q": "会議"}).json()["data"]
    assert any("会議" in it["subject"] for it in r["items"])


def test_search_by_sender(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    r = client.get("/api/mails", params={"q": "Mira"}).json()["data"]
    assert r["total"] == 1
    assert r["items"][0]["from_name"] == "Mira"


def test_filter_has_attachment(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    r = client.get("/api/mails", params={"has_attachment": "yes"}).json()["data"]
    # Only the Japanese meeting mail has a non-inline PDF attachment
    assert r["total"] == 1
    assert r["items"][0]["has_attachments"] is True


def test_soft_delete_and_restore(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    listing = client.get("/api/mails").json()["data"]
    assert listing["total"] == 5
    target = listing["items"][0]["id"]

    # delete
    r = client.request("DELETE", "/api/mails", json={"ids": [target]})
    assert r.status_code == 200
    assert r.json()["data"]["deleted"] == 1

    # main listing now hides it
    after = client.get("/api/mails").json()["data"]
    assert after["total"] == 4
    assert all(m["id"] != target for m in after["items"])

    # detail returns 404
    assert client.get(f"/api/mails/{target}").status_code == 404

    # trash listing shows it
    trash = client.get("/api/trash").json()["data"]
    assert trash["total"] == 1
    assert trash["items"][0]["id"] == target
    assert trash["items"][0]["deleted_at"] is not None

    # restore
    r = client.post("/api/mails/restore", json={"ids": [target]})
    assert r.json()["data"]["restored"] == 1

    after2 = client.get("/api/mails").json()["data"]
    assert after2["total"] == 5
