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


def test_tag_crud(tmp_path):
    client = TestClient(app)

    # initially empty
    assert client.get("/api/tags").json()["data"]["items"] == []

    # create
    r = client.post("/api/tags", json={"name": "财务", "color": "rose"}).json()["data"]
    tag_id = r["id"]
    assert r["name"] == "财务"
    assert r["color"] == "rose"

    # duplicate name returns existing (idempotent)
    again = client.post("/api/tags", json={"name": "财务"}).json()["data"]
    assert again["id"] == tag_id

    # listing shows it with count=0
    items = client.get("/api/tags").json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["count"] == 0

    # rename + recolor
    upd = client.patch(f"/api/tags/{tag_id}", json={"name": "Finance", "color": "amber"}).json()["data"]
    assert upd["name"] == "Finance"
    assert upd["color"] == "amber"

    # delete
    client.delete(f"/api/tags/{tag_id}")
    assert client.get("/api/tags").json()["data"]["items"] == []


def test_mail_tag_attach_and_filter(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    listing = client.get("/api/mails").json()["data"]["items"]
    target = next(m for m in listing if "campaign" in m["subject"].lower())["id"]

    # create tag + attach
    tag = client.post("/api/tags", json={"name": "Marketing"}).json()["data"]
    r = client.post(f"/api/mails/{target}/tags", json={"tag_id": tag["id"]})
    assert r.status_code == 200

    # detail shows the tag
    det = client.get(f"/api/mails/{target}").json()["data"]
    assert any(t["name"] == "Marketing" for t in det["tags"])

    # list also shows the tag
    listing2 = client.get("/api/mails").json()["data"]["items"]
    item = next(m for m in listing2 if m["id"] == target)
    assert any(t["name"] == "Marketing" for t in item["tags"])

    # filter by tag
    filtered = client.get(f"/api/mails?tags={tag['id']}").json()["data"]
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == target

    # tag list count = 1 (since target is not deleted)
    tag_list = client.get("/api/tags").json()["data"]["items"]
    assert tag_list[0]["count"] == 1

    # detach
    client.delete(f"/api/mails/{target}/tags/{tag['id']}")
    det2 = client.get(f"/api/mails/{target}").json()["data"]
    assert det2["tags"] == []


def test_stats(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    s = client.get("/api/stats").json()["data"]
    assert s["mail_count"] == 5
    assert s["trash_count"] == 0
    assert s["attachment_count"] >= 1  # the meeting PDF (+ inline png)
    assert s["disk_used_bytes"] > 0
    assert s["trash_retention_days"] == 30


def test_admin_reset_requires_confirm(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest_and_wait(client, zip_path)

    bad = client.post("/api/admin/reset", json={"confirm": "yes"})
    assert bad.status_code == 400

    ok = client.post("/api/admin/reset", json={"confirm": "DELETE"})
    assert ok.status_code == 200
    after = client.get("/api/mails").json()["data"]
    assert after["total"] == 0
    assert client.get("/api/stats").json()["data"]["disk_used_bytes"] == 0
