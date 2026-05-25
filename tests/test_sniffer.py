from __future__ import annotations

import zipfile
from pathlib import Path

from app.services.extractor import _looks_like_rfc822, find_eml_files


RFC822_SAMPLE = (
    b"From: Alice <alice@example.com>\r\n"
    b"To: Bob <bob@example.com>\r\n"
    b"Subject: Hi there\r\n"
    b"Date: Mon, 01 Sep 2024 12:00:00 +0000\r\n"
    b"Message-ID: <abc123@example.com>\r\n"
    b"\r\n"
    b"This is the body.\r\n"
)


def test_sniffs_no_extension_email(tmp_path: Path):
    p = tmp_path / "no_ext_email"
    p.write_bytes(RFC822_SAMPLE)
    assert _looks_like_rfc822(p) is True


def test_sniffs_txt_renamed_email(tmp_path: Path):
    p = tmp_path / "exported.txt"
    p.write_bytes(RFC822_SAMPLE)
    assert _looks_like_rfc822(p) is True


def test_rejects_plain_text_log(tmp_path: Path):
    p = tmp_path / "app.log"
    p.write_bytes(b"2024-09-01 12:00:00 INFO starting up\n2024-09-01 12:00:01 WARN low memory\n")
    assert _looks_like_rfc822(p) is False


def test_rejects_pdf_magic(tmp_path: Path):
    p = tmp_path / "doc.bin"
    p.write_bytes(b"%PDF-1.4\nFrom: x@y.z\nTo: a@b.c\nSubject: fake\nMessage-ID: <x@y>\n")
    assert _looks_like_rfc822(p) is False


def test_rejects_tiny_file(tmp_path: Path):
    p = tmp_path / "tiny"
    p.write_bytes(b"From:")
    assert _looks_like_rfc822(p) is False


def test_find_eml_files_picks_up_sniffed(tmp_path: Path):
    """find_eml_files should return both .eml and content-sniffed emails."""
    a = tmp_path / "a.eml"
    a.write_bytes(RFC822_SAMPLE.replace(b"abc123", b"a-id"))
    b = tmp_path / "no_ext"
    b.write_bytes(RFC822_SAMPLE.replace(b"abc123", b"b-id"))
    c = tmp_path / "c.txt"
    c.write_bytes(b"not an email, just a regular text file with some content\n")
    d = tmp_path / "d.txt"
    d.write_bytes(RFC822_SAMPLE.replace(b"abc123", b"d-id"))

    found = find_eml_files(tmp_path)
    names = {p.name for p in found}
    assert "a.eml" in names      # explicit .eml
    assert "no_ext" in names     # sniffed
    assert "d.txt" in names      # sniffed (renamed)
    assert "c.txt" not in names  # plain text excluded


def test_zip_with_no_extension_email(tmp_path: Path):
    """End-to-end: zip containing a file with no extension that's actually an
    email — extractor + find_eml_files + sniffing should pick it up."""
    from app.services.extractor import extract_recursive

    src = tmp_path / "outer.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("inbox/exported", RFC822_SAMPLE)

    out = tmp_path / "out"
    extract_recursive(src, out)
    found = find_eml_files(out)
    assert len(found) == 1
    assert found[0].name == "exported"
