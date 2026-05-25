from __future__ import annotations

from app.services.sanitizer import sanitize_html


def test_strips_script_and_event_handlers():
    out = sanitize_html('<p onclick="alert(1)">hi</p><script>alert(2)</script>', {})
    assert "onclick" not in out
    assert "<script" not in out
    assert "hi" in out


def test_rewrites_cid_to_attachment_url():
    html = '<img src="cid:abc123"/>'
    out = sanitize_html(html, {"abc123": "att-XYZ"})
    assert '/api/attachments/att-XYZ?disposition=inline' in out
    assert "cid:" not in out


def test_unknown_cid_marked_missing():
    html = '<img src="cid:nope"/>'
    out = sanitize_html(html, {})
    assert "data-cid-missing" in out


def test_remote_image_neutralised():
    html = '<img src="https://tracker.example.com/p.gif"/>'
    out = sanitize_html(html, {})
    # original src removed (no naked `src="https://` left), moved to data-src
    assert ' src="https://' not in out
    assert 'data-src="https://tracker.example.com/p.gif"' in out


def test_keeps_safe_styling():
    html = '<p style="color:red;font-size:14px">hi</p>'
    out = sanitize_html(html, {})
    assert "color: red" in out or 'color:red' in out
