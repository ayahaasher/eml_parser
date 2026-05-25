from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.config import settings
from app.services.extractor import ExtractError, extract_recursive, find_eml_files
from tests._build_fixtures import build_sample_zip


@pytest.fixture
def tmp_workdir(tmp_path: Path) -> Path:
    return tmp_path


def test_extracts_nested_zip(tmp_workdir: Path):
    src = build_sample_zip(tmp_workdir / "sample.zip")
    out = tmp_workdir / "out"
    stats = extract_recursive(src, out)
    emls = find_eml_files(out)
    names = {p.name for p in emls}
    assert {"q3-report.eml", "campaign.eml", "deploy.eml", "meeting.eml", "billing.eml"} == names
    assert stats.archives_seen == 2  # outer + nested
    assert stats.max_depth_seen >= 1


def test_zipslip_blocked(tmp_workdir: Path, monkeypatch):
    src = tmp_workdir / "evil.zip"
    with zipfile.ZipFile(src, "w") as zf:
        zf.writestr("../escape.eml", b"x")
    out = tmp_workdir / "out"
    with pytest.raises(ExtractError, match="unsafe path"):
        extract_recursive(src, out)


def test_too_many_files_blocked(tmp_workdir: Path, monkeypatch):
    monkeypatch.setattr(settings, "max_files", 5)
    src = tmp_workdir / "many.zip"
    with zipfile.ZipFile(src, "w") as zf:
        for i in range(20):
            zf.writestr(f"f{i}.txt", b"x")
    out = tmp_workdir / "out"
    with pytest.raises(ExtractError, match="too many files"):
        extract_recursive(src, out)


def test_depth_limit(tmp_workdir: Path, monkeypatch):
    monkeypatch.setattr(settings, "max_depth", 1)
    # build a 3-level nested zip: outer -> mid -> inner
    inner_buf = io.BytesIO()
    with zipfile.ZipFile(inner_buf, "w") as z:
        z.writestr("a.eml", b"x")
    mid_buf = io.BytesIO()
    with zipfile.ZipFile(mid_buf, "w") as z:
        z.writestr("inner.zip", inner_buf.getvalue())
    src = tmp_workdir / "outer.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("mid.zip", mid_buf.getvalue())
    with pytest.raises(ExtractError, match="depth exceeded"):
        extract_recursive(src, tmp_workdir / "out")
