"""FTS5 search index for mails.

Single-table virtual table mirroring (subject, from_addr, to_addrs, body_text)
keyed by mail_id. We rewrite (delete + re-insert) on every update so the
indexer stays simple. SQLite FTS5 supports unicode61 tokenization which gives
reasonable Chinese/Japanese tokenization at the character level — good enough
for MVP. If we need better CJK relevance later, swap the tokenizer.

Soft-deleted mails are kept in the FTS table; list queries filter them out via
a JOIN with `mail.deleted_at IS NULL`.
"""
from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Mail


def index_mail(db: Session, mail: Mail, body_text: str) -> None:
    db.execute(text("DELETE FROM mail_fts WHERE mail_id = :id"), {"id": mail.id})
    db.execute(
        text(
            "INSERT INTO mail_fts (mail_id, subject, from_addr, to_addrs, body_text) "
            "VALUES (:id, :subject, :from_addr, :to_addrs, :body)"
        ),
        {
            "id": mail.id,
            "subject": mail.subject or "",
            "from_addr": mail.from_addr or "",
            "to_addrs": " ".join(mail.to_addrs_json or []),
            "body": body_text or "",
        },
    )


def remove_from_index(db: Session, mail_id: str) -> None:
    db.execute(text("DELETE FROM mail_fts WHERE mail_id = :id"), {"id": mail_id})


def fts_match_ids(db: Session, query: str) -> list[str]:
    """Return mail ids matching FTS query, ordered by relevance.

    Empty/whitespace query returns []. We sanitize special chars by quoting
    the whole query as a phrase, so users can paste anything safely; FTS5
    operators (`AND`, `OR`, `NEAR`) are not exposed at this layer.
    """
    q = query.strip()
    if not q:
        return []
    # quote each token to avoid syntax errors on chars like ":(*"
    tokens = [tok for tok in q.split() if tok]
    if not tokens:
        return []
    fts_q = " ".join(f'"{tok.replace(chr(34), chr(34) * 2)}"' for tok in tokens)
    rows = db.execute(
        text("SELECT mail_id FROM mail_fts WHERE mail_fts MATCH :q ORDER BY rank"),
        {"q": fts_q},
    ).all()
    return [r[0] for r in rows]
