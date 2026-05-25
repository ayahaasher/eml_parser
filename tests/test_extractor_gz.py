from __future__ import annotations

import gzip
import io
import zipfile
from pathlib import Path

import pytest

from app.config import settings
from app.services.extractor import ExtractError, extract_recursive, find_eml_files


def _eml_bytes(subject: str = "Hello") -> bytes:
    return (
        f"From: a@example.com\r\n"
        f"To: b@example.com\r\n"
        f"Subject: {subject}\r\n"
        f"Message-ID: <gz-test-{subject}@example.com>\r\n"
        f"Date: Mon, 01 Sep 2024 12:00:00 +0000\r\n"
        f"\r\n"
        f"Body of {subject}.\r\n"
    ).encode()


def test_standalone_gz_eml(tmp_path: Path):
    src = tmp_path / "single.eml.gz"
    src.write_bytes(gzip.compress(_eml_bytes("Single")))

    out = tmp_path / "out"
    stats = extract_recursive(src, out)
    emls = find_eml_files(out)
    assert len(emls) == 1
    assert emls[0].name == "single.eml"
    assert b"Single" in emls[0].read_bytes()
    assert stats.file_count == 1


def test_zip_with_nested_gz(tmp_path: Path):
    """zip containing an .eml.gz: outer extract → inner gz auto-recursed."""
    inner_gz = gzip.compress(_eml_bytes("Nested"))
    src = tmp_path / "outer.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("payload/inner.eml.gz", inner_gz)

    out = tmp_path / "out"
    stats = extract_recursive(src, out)
    emls = find_eml_files(out)
    names = {p.name for p in emls}
    assert "inner.eml" in names
    assert stats.archives_seen == 2  # outer zip + inner gz


def test_gz_size_limit(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "max_single_file_bytes", 100)
    payload = b"X" * 1024
    src = tmp_path / "big.eml.gz"
    src.write_bytes(gzip.compress(payload))
    with pytest.raises(ExtractError, match="too large"):
        extract_recursive(src, tmp_path / "out")
