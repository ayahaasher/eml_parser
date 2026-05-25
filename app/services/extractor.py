from __future__ import annotations

import gzip
import re
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.utils.paths import is_safe_relpath


ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz"}


class ExtractError(Exception):
    pass


@dataclass
class ExtractStats:
    file_count: int = 0
    bytes_total: int = 0
    archives_seen: int = 0
    max_depth_seen: int = 0


def is_archive(name: str) -> bool:
    n = name.lower()
    if n.endswith(".tar.gz") or n.endswith(".tgz"):
        return True
    return Path(n).suffix in ARCHIVE_EXTS


def _check_limits(stats: ExtractStats) -> None:
    if stats.file_count > settings.max_files:
        raise ExtractError(f"too many files (>{settings.max_files})")
    if stats.bytes_total > settings.max_archive_bytes:
        raise ExtractError(f"total bytes exceeded ({stats.bytes_total} > {settings.max_archive_bytes})")


def _extract_zip(src: Path, dst: Path, stats: ExtractStats) -> None:
    with zipfile.ZipFile(src) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            if not is_safe_relpath(info.filename):
                raise ExtractError(f"unsafe path in archive: {info.filename}")
            if info.file_size > settings.max_single_file_bytes:
                raise ExtractError(f"single file too large: {info.filename} ({info.file_size})")
            stats.file_count += 1
            stats.bytes_total += info.file_size
            _check_limits(stats)
            target = dst / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src_f, target.open("wb") as out_f:
                # copy bounded by max_single_file_bytes; ZipFile already enforces declared size
                while True:
                    chunk = src_f.read(1 << 16)
                    if not chunk:
                        break
                    out_f.write(chunk)


def _extract_tar(src: Path, dst: Path, stats: ExtractStats) -> None:
    mode = "r:*"
    with tarfile.open(src, mode) as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            if not is_safe_relpath(member.name):
                raise ExtractError(f"unsafe path in archive: {member.name}")
            if member.size > settings.max_single_file_bytes:
                raise ExtractError(f"single file too large: {member.name} ({member.size})")
            stats.file_count += 1
            stats.bytes_total += member.size
            _check_limits(stats)
            target = dst / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            ef = tf.extractfile(member)
            if ef is None:
                continue
            with target.open("wb") as out_f:
                while True:
                    chunk = ef.read(1 << 16)
                    if not chunk:
                        break
                    out_f.write(chunk)


def _extract_7z(src: Path, dst: Path, stats: ExtractStats) -> None:
    try:
        import py7zr
    except ImportError as e:
        raise ExtractError(f"py7zr not installed: {e}") from e
    with py7zr.SevenZipFile(src, mode="r") as z:
        # py7zr extracts to disk in one shot; we accept and tally afterwards
        z.extractall(path=dst)
    # walk and validate post-hoc
    for p in dst.rglob("*"):
        if p.is_file():
            rel = p.relative_to(dst).as_posix()
            if not is_safe_relpath(rel):
                raise ExtractError(f"unsafe path in 7z: {rel}")
            sz = p.stat().st_size
            if sz > settings.max_single_file_bytes:
                raise ExtractError(f"single file too large: {rel} ({sz})")
            stats.file_count += 1
            stats.bytes_total += sz
            _check_limits(stats)


def _extract_rar(src: Path, dst: Path, stats: ExtractStats) -> None:
    try:
        import rarfile
    except ImportError as e:
        raise ExtractError(f"rarfile not installed: {e}") from e
    try:
        with rarfile.RarFile(src) as rf:
            for info in rf.infolist():
                if info.isdir():
                    continue
                name = info.filename
                if not is_safe_relpath(name):
                    raise ExtractError(f"unsafe path in rar: {name}")
                if info.file_size > settings.max_single_file_bytes:
                    raise ExtractError(f"single file too large: {name} ({info.file_size})")
                stats.file_count += 1
                stats.bytes_total += info.file_size
                _check_limits(stats)
            rf.extractall(path=dst)
    except rarfile.NeedFirstVolume as e:
        raise ExtractError(f"multi-volume rar not supported: {e}") from e


def _extract_single_gz(src: Path, dst: Path, stats: ExtractStats) -> None:
    """Decompress a standalone gzipped file (e.g. `inbox.eml.gz`).

    Different from .tar.gz which is a tar archive *of* a gzip stream.
    The output filename strips the `.gz` suffix; if the result has no
    extension we fall back to `<stem>.eml` so the worker picks it up.
    """
    name = src.name
    base = name[:-3] if name.lower().endswith(".gz") else name + ".out"
    if not base or base in (".", ".."):
        base = "decompressed.eml"
    if not is_safe_relpath(base):
        raise ExtractError(f"unsafe gz inner name: {name}")

    target = dst / base
    target.parent.mkdir(parents=True, exist_ok=True)

    bytes_written = 0
    with gzip.open(src, "rb") as gz, target.open("wb") as out:
        while True:
            chunk = gz.read(1 << 16)
            if not chunk:
                break
            bytes_written += len(chunk)
            if bytes_written > settings.max_single_file_bytes:
                target.unlink(missing_ok=True)
                raise ExtractError(f"gz output too large: {name} (>{settings.max_single_file_bytes})")
            stats.bytes_total += len(chunk)
            if stats.bytes_total > settings.max_archive_bytes:
                target.unlink(missing_ok=True)
                raise ExtractError(f"total bytes exceeded ({stats.bytes_total} > {settings.max_archive_bytes})")
            out.write(chunk)
    stats.file_count += 1
    _check_limits(stats)


def _dispatch(src: Path, dst: Path, stats: ExtractStats) -> None:
    name = src.name.lower()
    if name.endswith(".zip"):
        _extract_zip(src, dst, stats)
    elif name.endswith(".tar.gz") or name.endswith(".tgz") or name.endswith(".tar"):
        _extract_tar(src, dst, stats)
    elif name.endswith(".7z"):
        _extract_7z(src, dst, stats)
    elif name.endswith(".rar"):
        _extract_rar(src, dst, stats)
    elif name.endswith(".gz"):
        # standalone gzip (single-file): decompress to dst/<basename without .gz>
        _extract_single_gz(src, dst, stats)
    else:
        raise ExtractError(f"unsupported archive type: {src.name}")


def extract_recursive(src: Path, work_dir: Path, depth: int = 0, stats: ExtractStats | None = None) -> ExtractStats:
    """Extract `src` into `work_dir`. Recurse into nested archives up to settings.max_depth.

    Returns ExtractStats. Raises ExtractError on safety violations.
    """
    stats = stats or ExtractStats()
    stats.max_depth_seen = max(stats.max_depth_seen, depth)
    if depth > settings.max_depth:
        raise ExtractError(f"archive depth exceeded {settings.max_depth}")
    if not src.exists():
        raise ExtractError(f"source not found: {src}")

    work_dir.mkdir(parents=True, exist_ok=True)
    stats.archives_seen += 1
    _dispatch(src, work_dir, stats)

    # find nested archives and recurse
    nested = [p for p in work_dir.rglob("*") if p.is_file() and is_archive(p.name)]
    for arc in nested:
        sub_dst = arc.parent / (arc.stem + "__extracted")
        try:
            extract_recursive(arc, sub_dst, depth=depth + 1, stats=stats)
        finally:
            try:
                arc.unlink()
            except OSError:
                pass
    return stats


def find_eml_files(root: Path) -> list[Path]:
    """Locate emails in an extracted tree.

    Two passes:
    1. Files with a `.eml` suffix (case-insensitive) — fast and unambiguous.
    2. Content sniff on remaining files (no suffix, .txt, .msg-but-actually-rfc822):
       read the first 4 KB and look for RFC822 header lines. This catches
       emails dragged out of Mail.app/Outlook that lost their extension and
       `.txt`-renamed exports — common in real-world archives.

    Returns a sorted, de-duplicated list. Skips obvious binaries (PDF, ZIP)
    and tiny files (< 16 bytes).
    """
    seen: set[Path] = set()
    out: list[Path] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() == ".eml":
            if p not in seen:
                seen.add(p)
                out.append(p)
    for p in root.rglob("*"):
        if p in seen or not p.is_file():
            continue
        if _looks_like_rfc822(p):
            seen.add(p)
            out.append(p)
    return sorted(out)


# Magic-byte prefixes for formats we should never treat as emails even if their
# header bytes accidentally look like ASCII.
_BINARY_MAGICS: tuple[bytes, ...] = (
    b"%PDF-",            # PDF
    b"PK\x03\x04",       # ZIP / docx / xlsx
    b"\x1f\x8b",         # gzip
    b"Rar!\x1a\x07",     # RAR
    b"7z\xbc\xaf\x27\x1c",  # 7z
    b"\xd0\xcf\x11\xe0", # OLE / msg / .doc
    b"\x89PNG\r\n",      # PNG
    b"\xff\xd8\xff",     # JPEG
    b"GIF8",             # GIF
)

_HEADER_LINE_RE = re.compile(rb"^[A-Za-z][A-Za-z0-9-]{1,40}:\s", re.MULTILINE)
_REQUIRED_TOKENS = (b"\nFrom:", b"\nSubject:", b"\nMessage-ID:", b"\nMessage-Id:", b"\nDate:", b"\nTo:")


def _looks_like_rfc822(p: Path) -> bool:
    """Cheap content-sniff: read first 4 KB, decide if it parses as an email header.

    Heuristic, not a full parser. Goal: catch real emails that lost their
    `.eml` suffix without false-positiving on plain text logs.
    """
    try:
        size = p.stat().st_size
    except OSError:
        return False
    if size < 16 or size > settings.max_single_file_bytes:
        return False
    try:
        with p.open("rb") as f:
            head = f.read(4096)
    except OSError:
        return False
    if not head:
        return False
    if any(head.startswith(m) for m in _BINARY_MAGICS):
        return False

    # Need at least 3 header-shaped lines AND at least 2 of the required tokens
    leading = b"\n" + head  # so MULTILINE regex finds the first header too
    matches = _HEADER_LINE_RE.findall(leading)
    if len(matches) < 3:
        return False
    token_hits = sum(1 for t in _REQUIRED_TOKENS if t in leading)
    return token_hits >= 2
