"""Outreach Drafter tables.

One row is one generated set of connection notes plus its follow-up sequence.
Rows are tenant-owned and reached only through a `user_id` filter.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class OutreachDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A generated outreach draft: three notes and a three-step follow-up."""

    __tablename__ = "outreach_drafts"
    __table_args__ = (UniqueConstraint("id", "user_id", name="uq_outreach_drafts_id_user"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    person_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    target_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    goal: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    notes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    follow_ups: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    generation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    user: Mapped[User] = relationship()
