"""HTML sanitizer for email bodies.

- bleach-based whitelist
- `cid:xxx` images rewritten to `/api/attachments/{att_id}?disposition=inline`
- remote `<img src="http(s):...">` neutralized: src removed, original kept in `data-src`
  so the frontend "show remote images" button can restore it
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

import bleach
from bleach.css_sanitizer import CSSSanitizer


ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "div", "em", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "i", "img", "li", "ol", "p", "pre", "span", "strong", "sub", "sup", "table",
    "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul", "font",
}
ALLOWED_ATTRS = {
    "*": ["class", "style", "id", "title"],
    "a": ["href", "name", "target", "rel"],
    "img": ["src", "alt", "width", "height", "data-src"],
    "td": ["colspan", "rowspan", "align", "valign"],
    "th": ["colspan", "rowspan", "align", "valign"],
    "font": ["color", "size", "face"],
}
ALLOWED_PROTOCOLS = ["http", "https", "mailto", "cid", "data"]
CSS_SANITIZER = CSSSanitizer(
    allowed_css_properties=[
        "color", "background-color", "background", "text-align", "font-weight", "font-style",
        "font-family", "font-size", "line-height", "margin", "margin-top", "margin-right",
        "margin-bottom", "margin-left", "padding", "padding-top", "padding-right",
        "padding-bottom", "padding-left", "border", "border-top", "border-right",
        "border-bottom", "border-left", "border-radius", "width", "height", "max-width",
        "min-width", "max-height", "min-height", "display", "vertical-align", "text-decoration",
    ],
)


def sanitize_html(html: str, cid_to_attachment: dict[str, str], trusted_domains: list[str] | None = None) -> str:
    """Sanitize body HTML and rewrite cid:/remote images.

    `cid_to_attachment` maps content-id (without angle brackets) to attachment id.
    `trusted_domains` skips remote-image neutralization for matching hosts —
    used by the settings whitelist so well-known senders (mailchimp, etc.)
    just work.
    """
    cleaned = bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRS,
        protocols=ALLOWED_PROTOCOLS,
        css_sanitizer=CSS_SANITIZER,
        strip=True,
        strip_comments=True,
    )
    return _rewrite_images(cleaned, cid_to_attachment, trusted_domains or [])


_CID_RE = re.compile(r'(?:src|data-src)\s*=\s*"cid:([^"]+)"', re.IGNORECASE)
_REMOTE_RE = re.compile(r'<img\b([^>]*?)\bsrc\s*=\s*"(https?://([^"/]+)[^"]*)"', re.IGNORECASE)


def _rewrite_images(html: str, cid_to_attachment: dict[str, str], trusted_domains: list[str]) -> str:
    def cid_sub(m: re.Match[str]) -> str:
        cid = m.group(1).strip().strip("<>")
        att_id = cid_to_attachment.get(cid)
        if not att_id:
            return 'data-cid-missing="' + cid + '"'
        return f'src="/api/attachments/{att_id}?disposition=inline"'

    out = _CID_RE.sub(cid_sub, html)

    trust_set = {d.lower() for d in trusted_domains}

    def remote_sub(m: re.Match[str]) -> str:
        attrs = m.group(1)
        url = m.group(2)
        host = m.group(3).lower()
        # exact host or subdomain match
        if host in trust_set or any(host.endswith("." + d) for d in trust_set):
            return f'<img{attrs}src="{url}"'
        return f'<img{attrs}data-src="{url}"'

    out = _REMOTE_RE.sub(remote_sub, out)
    return out


def text_excerpt(text: str, n: int = 240) -> str:
    """Extract the first n meaningful characters for previews / fallbacks."""
    if not text:
        return ""
    flat = " ".join(text.split())
    return flat[:n]
