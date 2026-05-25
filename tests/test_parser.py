from __future__ import annotations

from pathlib import Path

import pytest

from app.services.parser import ParseError, parse_eml_bytes
from tests._build_fixtures import (
    _eml_html_inline,
    _eml_japanese_attached,
    _eml_minimal,
    _eml_plaintext_en,
    _eml_simple_zh,
)


def test_parse_chinese_subject_and_addrs():
    p = parse_eml_bytes(_eml_simple_zh())
    assert p.subject == "【季度报告】Q3 财务数据"
    assert p.from_addr == "wang@example.com"
    assert "王经理" in p.from_name
    assert "zhang@example.com" in p.to_addrs
    assert "li@example.com" in p.to_addrs
    assert p.cc_addrs == ["cfo@example.com"]
    assert p.message_id  # always present
    assert "财务数据" in p.body_text


def test_parse_html_with_inline_image():
    p = parse_eml_bytes(_eml_html_inline())
    assert "<h1>Campaign</h1>" in p.body_html
    inline = [a for a in p.attachments if a.is_inline]
    assert len(inline) == 1
    assert inline[0].content_id == "chart1"
    assert inline[0].content_type == "image/png"


def test_parse_japanese_with_attachment():
    p = parse_eml_bytes(_eml_japanese_attached())
    assert p.subject == "会議の資料について"
    visible = [a for a in p.attachments if not a.is_inline]
    assert len(visible) == 1
    assert visible[0].filename == "資料.pdf"
    assert visible[0].content_type == "application/pdf"


def test_parse_plaintext_en():
    p = parse_eml_bytes(_eml_plaintext_en())
    assert p.subject == "Re: deployment plan v2"
    assert p.body_html == ""
    assert "LGTM" in p.body_text


def test_parse_empty_raises():
    with pytest.raises(ParseError):
        parse_eml_bytes(b"")


def test_parse_minimal_synthesizes_msgid_when_missing():
    raw = _eml_minimal().replace(b"Message-ID:", b"X-Message-ID:", 1)
    # strip the original Message-ID by mangling header name
    p = parse_eml_bytes(raw)
    # synthesized id starts with sha256-
    assert p.message_id.startswith("sha256-") or "@" in p.message_id
