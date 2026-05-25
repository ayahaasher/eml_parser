from __future__ import annotations

from datetime import datetime
from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


from app.utils.clock import utcnow


class Base(DeclarativeBase):
    pass


class IngestJob(Base):
    __tablename__ = "ingest_job"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/running/done/failed/cancelled
    total: Mapped[int] = mapped_column(Integer, default=0)
    parsed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)


class Mail(Base):
    __tablename__ = "mail"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    job_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("ingest_job.id"), nullable=True, index=True)
    source_archive: Mapped[str | None] = mapped_column(String(512), nullable=True)
    eml_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    message_id: Mapped[str] = mapped_column(String(512), index=True)

    subject: Mapped[str] = mapped_column(String(1024), default="")
    from_addr: Mapped[str] = mapped_column(String(512), default="", index=True)
    from_name: Mapped[str] = mapped_column(String(512), default="")
    to_addrs_json: Mapped[list] = mapped_column(JSON, default=list)
    cc_addrs_json: Mapped[list] = mapped_column(JSON, default=list)
    bcc_addrs_json: Mapped[list] = mapped_column(JSON, default=list)

    date_utc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    has_attachments: Mapped[bool] = mapped_column(default=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)

    body_text_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    body_html_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    raw_eml_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    attachments: Mapped[list[Attachment]] = relationship(
        "Attachment", back_populates="mail", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("message_id", name="uq_mail_message_id"),
        Index("ix_mail_date_from", "date_utc", "from_addr"),
    )


class Attachment(Base):
    __tablename__ = "attachment"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    mail_id: Mapped[str] = mapped_column(String(32), ForeignKey("mail.id"), index=True)
    filename: Mapped[str] = mapped_column(String(512), default="")
    content_type: Mapped[str] = mapped_column(String(128), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    disk_path: Mapped[str] = mapped_column(String(512), default="")
    is_inline: Mapped[bool] = mapped_column(default=False)
    content_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    mail: Mapped[Mail] = relationship("Mail", back_populates="attachments")


class Tag(Base):
    __tablename__ = "tag"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    color: Mapped[str] = mapped_column(String(16), default="sky")


class MailTag(Base):
    __tablename__ = "mail_tag"
    mail_id: Mapped[str] = mapped_column(String(32), ForeignKey("mail.id"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(Integer, ForeignKey("tag.id"), primary_key=True)


class Setting(Base):
    """Runtime config persisted in DB. Loaded once at startup, written via /api/settings."""
    __tablename__ = "setting"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class DomainOrg(Base):
    """Cache of domain → organization name resolutions. Populated by background daemon."""
    __tablename__ = "domain_org"

    domain: Mapped[str] = mapped_column(String(256), primary_key=True)
    org_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
