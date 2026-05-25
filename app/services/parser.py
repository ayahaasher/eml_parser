from __future__ import annotations

import email
import email.policy
import email.utils
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path


CHARSET_FALLBACKS = ("utf-8", "gb18030", "gbk", "big5", "shift_jis", "euc-jp", "euc-kr", "latin-1")


@dataclass
class ParsedAttachment:
    filename: str
    content_type: str
    data: bytes
    is_inline: bool = False
    content_id: str | None = None


@dataclass
class ParsedMail:
    message_id: str
    subject: str = ""
    from_addr: str = ""
    from_name: str = ""
    to_addrs: list[str] = field(default_factory=list)
    cc_addrs: list[str] = field(default_factory=list)
    bcc_addrs: list[str] = field(default_factory=list)
    date_utc: datetime | None = None
    body_text: str = ""
    body_html: str = ""
    attachments: list[ParsedAttachment] = field(default_factory=list)
    raw_size: int = 0


class ParseError(Exception):
    pass


def _decode_bytes(data: bytes, declared_charset: str | None = None) -> str:
    """Best-effort decode with charset fallbacks."""
    candidates = []
    if declared_charset:
        candidates.append(declared_charset)
    candidates.extend(c for c in CHARSET_FALLBACKS if c not in candidates)
    for cs in candidates:
        try:
            return data.decode(cs)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def _addrs(value: str | None) -> list[str]:
    if not value:
        return []
    return [addr for _, addr in email.utils.getaddresses([value]) if addr]


def _name_addr(value: str | None) -> tuple[str, str]:
    if not value:
        return ("", "")
    pairs = email.utils.getaddresses([value])
    if not pairs:
        return ("", "")
    name, addr = pairs[0]
    return (name or "", addr or "")


def _parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _stable_message_id(msg: EmailMessage, raw_bytes: bytes) -> str:
    mid = msg.get("Message-ID") or msg.get("Message-Id")
    if mid:
        return mid.strip().strip("<>")
    # synthesize from sha256 to keep idempotency
    return f"sha256-{hashlib.sha256(raw_bytes).hexdigest()[:32]}@local"


def _walk_parts(msg: EmailMessage, parsed: ParsedMail) -> None:
    """Walk MIME parts, collect text/html bodies and attachments."""
    text_parts: list[str] = []
    html_parts: list[str] = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = (part.get_content_type() or "").lower()
        disp = (part.get_content_disposition() or "").lower()
        filename = part.get_filename()
        is_attachment = disp == "attachment" or (filename is not None)
        is_inline = disp == "inline"

        # bodies
        if not is_attachment and ctype in ("text/plain", "text/html"):
            payload = part.get_payload(decode=True) or b""
            text = _decode_bytes(payload, part.get_content_charset())
            if ctype == "text/plain":
                text_parts.append(text)
            else:
                html_parts.append(text)
            continue

        # attachments (incl. inline images)
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        cid = part.get("Content-ID")
        if cid:
            cid = cid.strip().strip("<>")
        parsed.attachments.append(
            ParsedAttachment(
                filename=filename or (cid or "attachment.bin"),
                content_type=ctype or "application/octet-stream",
                data=payload,
                is_inline=is_inline or bool(cid),
                content_id=cid,
            )
        )

    parsed.body_text = "\n\n".join(p for p in text_parts if p)
    parsed.body_html = "\n".join(p for p in html_parts if p)


def parse_eml_bytes(raw: bytes) -> ParsedMail:
    if not raw:
        raise ParseError("empty file")
    try:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
    except Exception as e:  # noqa: BLE001 — surface at API edge
        raise ParseError(f"failed to parse: {e}") from e
    if not isinstance(msg, EmailMessage):
        raise ParseError("not a MIME message")

    from_name, from_addr = _name_addr(msg.get("From"))
    parsed = ParsedMail(
        message_id=_stable_message_id(msg, raw),
        subject=str(msg.get("Subject") or "").strip(),
        from_addr=from_addr,
        from_name=from_name,
        to_addrs=_addrs(msg.get("To")),
        cc_addrs=_addrs(msg.get("Cc")),
        bcc_addrs=_addrs(msg.get("Bcc")),
        date_utc=_parse_date(msg.get("Date")),
        raw_size=len(raw),
    )
    _walk_parts(msg, parsed)
    return parsed


def parse_eml_file(path: Path) -> ParsedMail:
    return parse_eml_bytes(path.read_bytes())
