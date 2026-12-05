"""Network CRM tables.

Everything here is tenant-owned. Each root table carries `UNIQUE(id, user_id)`
so child tables can use composite foreign keys: a forged `connection_id` from
another tenant fails at the database, not only in the WHERE clause.

Raw CSV bytes are never stored. `imports` keeps provenance and counts only.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Import(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance for one upload. Deleting it removes the rows it created."""

    __tablename__ = "imports"
    __table_args__ = (UniqueConstraint("id", "user_id", name="uq_imports_id_user"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: `{"errors": [{"row": "12", "reason": "invalid_date"}], "warning_count": 3}`
    #: Never contains raw field values.
    error_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class Connection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "connections"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_connections_id_user"),
        UniqueConstraint("user_id", "dedupe_hash", name="uq_connections_user_dedupe"),
        CheckConstraint("status IN ('active', 'archived')", name="status"),
        ForeignKeyConstraint(
            ["import_id", "user_id"],
            ["imports.id", "imports.user_id"],
            ondelete="CASCADE",
            name="fk_connections_import_tenant",
        ),
        Index("ix_connections_user_follow_up", "user_id", "next_follow_up_on"),
        Index("ix_connections_user_last_contacted", "user_id", "last_contacted_on"),
        Index("ix_connections_user_company", "user_id", "company"),
        # URL is often blank in exports, so uniqueness only applies when present.
        Index(
            "uq_connections_user_linkedin_url",
            "user_id",
            "linkedin_url",
            unique=True,
            sqlite_where=text("linkedin_url IS NOT NULL"),
            postgresql_where=text("linkedin_url IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)

    first_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    last_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    company: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    position: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    linkedin_url: Mapped[str | None] = mapped_column(Text)
    connected_on: Mapped[date | None] = mapped_column(Date)
    email: Mapped[str | None] = mapped_column(String(320))

    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)

    last_contacted_on: Mapped[date | None] = mapped_column(Date)
    next_follow_up_on: Mapped[date | None] = mapped_column(Date)
    follow_up_note: Mapped[str | None] = mapped_column(String(500))

    #: sha256(lower(first|last|company)); makes a re-upload a no-op.
    dedupe_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ConnectionNote(UUIDPrimaryKeyMixin, Base):
    """Append-only note history, so editing a note never loses context."""

    __tablename__ = "connection_notes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["connection_id", "user_id"],
            ["connections.id", "connections.user_id"],
            ondelete="CASCADE",
            name="fk_connection_notes_connection_tenant",
        ),
        Index("ix_connection_notes_connection", "connection_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    connection_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Tag(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_tags_id_user"),
        # `name_normalized` is a maintained casefolded copy, which gives
        # case-insensitive uniqueness on SQLite and Postgres without a
        # functional index that Alembic cannot compare reliably.
        UniqueConstraint("user_id", "name_normalized", name="uq_tags_user_name"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    name_normalized: Mapped[str] = mapped_column(String(40), nullable=False)
    color: Mapped[str] = mapped_column(String(9), default="#64748b", nullable=False)


class ConnectionTag(Base):
    __tablename__ = "connection_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["connection_id", "user_id"],
            ["connections.id", "connections.user_id"],
            ondelete="CASCADE",
            name="fk_connection_tags_connection_tenant",
        ),
        ForeignKeyConstraint(
            ["tag_id", "user_id"],
            ["tags.id", "tags.user_id"],
            ondelete="CASCADE",
            name="fk_connection_tags_tag_tenant",
        ),
        Index("ix_connection_tags_tag", "tag_id"),
    )

    connection_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
