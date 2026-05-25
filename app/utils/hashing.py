from __future__ import annotations

import hashlib
import secrets
from pathlib import Path


def short_id(n: int = 12) -> str:
    return secrets.token_hex(n // 2)


def sha256_file(path: Path, chunk: int = 1 << 16) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
