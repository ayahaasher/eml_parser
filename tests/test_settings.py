from __future__ import annotations

import io
import tarfile

from fastapi.testclient import TestClient

from app.main import app
from tests._build_fixtures import build_sample_zip


def _ingest(client: TestClient, zip_path):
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


def test_settings_defaults():
    client = TestClient(app)
    r = client.get("/api/settings").json()["data"]
    assert r["trash_retention_days"] == 30
    assert r["trusted_image_domains"] == []
    assert r["max_files"] >= 1


def test_update_retention_and_trusted_domains():
    client = TestClient(app)
    r = client.patch("/api/settings", json={"trash_retention_days": 90}).json()["data"]
    assert r["trash_retention_days"] == 90

    r = client.patch("/api/settings", json={"trusted_image_domains": ["mailchimp.com", "FOO.bar/"]}).json()["data"]
    assert "mailchimp.com" in r["trusted_image_domains"]
    assert "foo.bar" in r["trusted_image_domains"]

    # validation
    bad = client.patch("/api/settings", json={"trash_retention_days": -5})
    assert bad.status_code == 400
    bad = client.patch("/api/settings", json={"trusted_image_domains": [123]})
    assert bad.status_code == 400


def test_trusted_domain_rewrite_in_html(tmp_path):
    """Trusted domain remote images get to keep their src; untrusted get data-src."""
    from app.services.sanitizer import sanitize_html
    html = (
        '<img src="https://tracker.example.com/p.gif"/>'
        '<img src="https://cdn.mailchimp.com/banner.png"/>'
    )
    out = sanitize_html(html, {}, trusted_domains=["mailchimp.com"])
    assert 'data-src="https://tracker.example.com/p.gif"' in out
    assert 'src="https://cdn.mailchimp.com/banner.png"' in out


def test_rebuild_index(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest(client, zip_path)

    # baseline: search works
    r1 = client.get("/api/mails", params={"q": "财务"}).json()["data"]
    assert r1["total"] >= 1

    r = client.post("/api/admin/rebuild-index")
    assert r.status_code == 200
    assert r.json()["data"]["reindexed"] == 5

    # still searchable after rebuild
    r2 = client.get("/api/mails", params={"q": "财务"}).json()["data"]
    assert r2["total"] >= 1


def test_backup_returns_tarball(tmp_path):
    zip_path = build_sample_zip(tmp_path / "s.zip")
    client = TestClient(app)
    _ingest(client, zip_path)

    r = client.post("/api/admin/backup")
    assert r.status_code == 200
    assert r.headers["content-type"] in ("application/gzip", "application/x-gzip")
    cd = r.headers["content-disposition"]
    assert "eml-parser-backup-" in cd

    tf = tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz")
    names = tf.getnames()
    # should include the db file and the storage tree
    assert any(n.endswith(".db") for n in names)
    assert any(n.startswith("storage") for n in names)
