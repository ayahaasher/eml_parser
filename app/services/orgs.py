from __future__ import annotations

import html as _html
import logging
import re
import socket
import ssl
import urllib.request
from datetime import datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import DomainOrg
from app.utils.clock import utcnow

log = logging.getLogger("orgs")

# ——— TTL constants ——————————————————————————————————————————————
_TTL_TITLE = 30       # days — homepage title is authoritative
_TTL_WHOIS = 30       # days — WHOIS registration data
_TTL_HEURISTIC = 7    # days — unverified guess
_TTL_FAILED = 3       # days — avoid hammering dead domains

# ——— HTTP scraping ——————————————————————————————————————————————
_USER_AGENT = "Mozilla/5.0 (compatible; EMLParser/1.0)"
_MAX_READ_BYTES = 64 * 1024
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

# Suffixes stripped from page titles (English + Chinese)
_TITLE_SUFFIXES = [
    " - Home", " - home", " | Home",
    " - Official Website", " | Official Website",
    " — Official Website",
    " - Login", " | Login", " - Sign in", " | Sign in",
    " - Welcome", " | Welcome",
    " - 官方网站", " | 官方网站", " -- 官方网站",
    " - 官网", " | 官网", " -- 官网",
    " - 首页", " | 首页", " -- 首页",
    " - 主页", " | 主页", " -- 主页",
    " - 欢迎页", " | 欢迎页",
    "首页 - ", "首页 | ", "首页 -- ",
    "Home - ", "Home | ", "Home -- ",
]

# Titles that are too generic to be useful
_GENERIC_TITLES = {
    "home", "index", "首页", "主页", "欢迎",
    "login", "sign in", "signin", "登录", "登陆",
    "admin", "管理",
}


def _scrape_title(domain: str) -> str | None:
    """Fetch the homepage <title> for *domain* via HTTP(S).

    Tries bare domain first, then www.<domain> — many sites only serve on www.
    """
    for host in (domain, f"www.{domain}"):
        for scheme in ("https", "http"):
            url = f"{scheme}://{host}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    # Only read from the original host to avoid redirect spam
                    body = resp.read(_MAX_READ_BYTES)
            except Exception:
                continue
            try:
                charset = resp.headers.get_content_charset()
                text = body.decode(charset or "utf-8", errors="replace")
            except (UnicodeDecodeError, LookupError):
                try:
                    text = body.decode("gb18030", errors="replace")
                except (UnicodeDecodeError, LookupError):
                    text = body.decode("utf-8", errors="replace")
            m = _TITLE_RE.search(text)
            if not m:
                continue
            raw = _html.unescape(m.group(1).strip())
            cleaned = _clean_title(raw)
            if cleaned:
                return cleaned
    return None


def _clean_title(raw: str) -> str:
    """Remove boilerplate suffixes and validate the title is meaningful."""
    t = raw.strip()
    # strip HTML tags inside title (rare but possible)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.strip()
    if not t:
        return ""
    for suffix in _TITLE_SUFFIXES:
        if t.endswith(suffix):
            t = t[: -len(suffix)].strip()
    for prefix in _TITLE_SUFFIXES:
        if t.startswith(prefix):
            t = t[len(prefix):].strip()
    # Reject over-long titles (likely raw HTML noise)
    if len(t) > 128:
        return ""
    if t.lower() in _GENERIC_TITLES:
        return ""
    return t


# ——— WHOIS lookup ————————————————————————————————————————————————
_WHOIS_IANA = ("whois.iana.org", 43)
_WHOIS_TIMEOUT = 8.0

# Patterns for extracting org name from whois response
_WHOIS_PATTERNS = [
    re.compile(r"^Registrant Organization:\s*(.+)$", re.M | re.I),
    re.compile(r"^OrgName:\s*(.+)$", re.M | re.I),
    re.compile(r"^organisation:\s*(.+)$", re.M | re.I),
    re.compile(r"^Organization:\s*(.+)$", re.M | re.I),
    re.compile(r"^org:\s*(.+)$", re.M | re.I),
    re.compile(r"^descr:\s*(.+)$", re.M | re.I),  # RIPE
    re.compile(r"^owner:\s*(.+)$", re.M | re.I),   # some ccTLDs
    re.compile(r"^Registrant:\s*(.+)$", re.M | re.I),
]

_REDACTED_RE = re.compile(
    r"redacted|private|anon|masked|withheld|not disclosed|REDACTED",
    re.I,
)


def _whois_query(host: str, query: str) -> str | None:
    """Send a single WHOIS query over raw socket. Returns response text or None."""
    try:
        with socket.create_connection((host, 43), timeout=_WHOIS_TIMEOUT) as sock:
            sock.sendall((query + "\r\n").encode("ascii"))
            chunks: list[bytes] = []
            while True:
                try:
                    chunk = sock.recv(4096)
                except TimeoutError:
                    break
                if not chunk:
                    break
                chunks.append(chunk)
                if len(chunks) > 128:  # 512 KB hard cap
                    break
            return b"".join(chunks).decode("utf-8", errors="replace")
    except Exception:
        return None


def _whois_lookup(domain: str) -> str | None:
    """Resolve organisation name via WHOIS. Returns None if not found or redacted."""
    tld = domain.rsplit(".", 1)[-1]
    if not tld:
        return None

    raw = _whois_query(_WHOIS_IANA[0], tld)
    if not raw:
        return None

    whois_server: str | None = None
    for line in raw.splitlines():
        line = line.strip()
        if line.lower().startswith("whois:"):
            whois_server = line.split(":", 1)[1].strip()
            break
    if not whois_server:
        return None

    raw = _whois_query(whois_server, domain)
    if not raw:
        return None

    for pat in _WHOIS_PATTERNS:
        m = pat.search(raw)
        if m:
            val = m.group(1).strip()
            if val and not _REDACTED_RE.search(val) and len(val) < 256:
                return val.replace("\r", "").replace("\n", ", ")
    return None


# ——— Domain heuristic —————————————————————————————————————————————
_COMMON_PREFIXES = {"www", "mail", "smtp", "pop", "imap", "webmail", "email", "mx", "m", "smtp-in", "pop3", "mailbox", "owa", "autodiscover"}
_WORD_SPLIT_RE = re.compile(r"[-_]+")


def _domain_heuristic(domain: str) -> str:
    """Derive a human-readable label from the domain name itself."""
    # Peel off known host prefixes
    parts = domain.lower().split(".")
    # Remove TLD(s) and common host prefixes
    meaningful = [p for p in parts if p not in _COMMON_PREFIXES]
    if not meaningful:
        meaningful = [p for p in parts]  # fallback: use all parts

    # Take the first significant segment as the core name
    core = meaningful[0]
    # Split on hyphens/underscores and capitalize
    words = _WORD_SPLIT_RE.split(core)
    return " ".join(w.capitalize() for w in words if w)


# ——— Orchestration ————————————————————————————————————————————————
def _upsert_cache(db: Session, domain: str, org_name: str | None, source: str, ttl_days: int) -> None:
    now = utcnow()
    expires = now + timedelta(days=ttl_days)
    row = db.get(DomainOrg, domain)
    if row is None:
        db.add(DomainOrg(domain=domain, org_name=org_name, source=source, resolved_at=now, expires_at=expires))
    else:
        row.org_name = org_name
        row.source = source
        row.resolved_at = now
        row.expires_at = expires


def resolve_domain(db: Session, domain: str) -> str | None:
    """Try to identify the organization behind *domain*.

    Checks cache first, then tries: HTTP title → WHOIS → heuristic.
    Caches the result in *db* and returns the org name (or None on failure).
    """
    domain = domain.strip().lower()
    if not domain or "." not in domain:
        return None

    # Check cache
    cached = db.get(DomainOrg, domain)
    if cached is not None and cached.org_name is not None and cached.expires_at is not None:
        if cached.expires_at > utcnow():
            return cached.org_name if cached.org_name != "" else None

    # —— try HTTP title ——
    title = _scrape_title(domain)
    if title:
        _upsert_cache(db, domain, title, "title", _TTL_TITLE)
        db.commit()
        log.debug("domain=%s resolved via title: %r", domain, title)
        return title

    # —— try WHOIS ——
    whois_org = _whois_lookup(domain)
    if whois_org:
        _upsert_cache(db, domain, whois_org, "whois", _TTL_WHOIS)
        db.commit()
        log.debug("domain=%s resolved via whois: %r", domain, whois_org)
        return whois_org

    # —— heuristic fallback ——
    heuristic = _domain_heuristic(domain)
    _upsert_cache(db, domain, heuristic, "heuristic", _TTL_HEURISTIC)
    db.commit()
    log.debug("domain=%s resolved via heuristic: %r", domain, heuristic)
    return heuristic


def resolve_domains_batch(domains: list[str]) -> None:
    """Resolve a batch of domains in a daemon thread. Each domain commits independently."""
    from app import db as dbmod

    session = dbmod.SessionLocal()
    try:
        for domain in domains:
            try:
                resolve_domain(session, domain)
            except Exception:
                log.exception("failed to resolve domain %s", domain)
    finally:
        session.close()


def get_org_map(db: Session, domains: set[str]) -> dict[str, str]:
    """Return {domain: org_name} for all non-expired, non-empty cached domains."""
    if not domains:
        return {}
    now = utcnow()
    rows = (
        db.query(DomainOrg.domain, DomainOrg.org_name)
        .filter(
            DomainOrg.domain.in_(domains),
            DomainOrg.org_name.isnot(None),
            DomainOrg.org_name != "",
            or_(DomainOrg.expires_at.is_(None), DomainOrg.expires_at > now),
        )
        .all()
    )
    return {r.domain: r.org_name for r in rows}


def extract_domain(addr: str) -> str | None:
    """Extract the domain part from an email address."""
    addr = addr.strip()
    if "@" in addr:
        return addr.rsplit("@", 1)[1].strip().lower()
    return None
