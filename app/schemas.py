from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


# ---------- envelope ----------
class OkEnvelope(BaseModel):
    ok: bool = True
    data: dict | list | None = None


class ErrEnvelope(BaseModel):
    ok: bool = False
    error: dict


# ---------- ingest ----------
class IngestResponse(BaseModel):
    job_id: str


class JobErrorItem(BaseModel):
    file: str
    reason: str


class JobStatus(BaseModel):
    id: str
    status: str
    total: int
    parsed: int
    failed: int
    started_at: datetime | None = None
    finished_at: datetime | None = None
    errors: list[JobErrorItem] = Field(default_factory=list)


# ---------- mail ----------
class MailListItem(BaseModel):
    id: str
    subject: str
    from_addr: str
    from_name: str
    from_org: str | None = None
    date_utc: datetime | None
    has_attachments: bool
    attachment_count: int
    size_bytes: int


class MailListResponse(BaseModel):
    items: list[MailListItem]
    total: int
    page: int
    page_size: int


class AttachmentInfo(BaseModel):
    id: str
    filename: str
    content_type: str
    size_bytes: int
    is_inline: bool


class MailDetail(BaseModel):
    id: str
    subject: str
    from_addr: str
    from_name: str
    from_org: str | None = None
    to_addrs: list[str]
    cc_addrs: list[str]
    bcc_addrs: list[str]
    to_orgs: dict[str, str] | None = None
    cc_orgs: dict[str, str] | None = None
    date_utc: datetime | None
    size_bytes: int
    body_text: str
    body_html_url: str
    raw_eml_url: str
    attachments: list[AttachmentInfo]
