"""AI provider and credential tables.

Phase 3: AI provider layer (BYO key encrypted at rest), with write-only
masked key entry, never returned by any endpoint, model names from env,
ai_usage_events recording, key pattern scan test.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class AICredential(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Encrypted AI API key, write-only.

    The key is encrypted with Fernet before storage. The `key_hint` shows the
    last 4 characters for user identification but never the full key.
    """

    __tablename__ = "ai_credentials"
    __table_args__ = (UniqueConstraint("user_id", name="uq_ai_credentials_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    api_key_enc: Mapped[bytes] = mapped_column(nullable=False)
    key_hint: Mapped[str] = mapped_column(String(16), nullable=False)
    rotated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="ai_credentials")


class AIUsageEvent(UUIDPrimaryKeyMixin, Base):
    """Immutable record of AI usage for analytics and rate limiting.

    No prompts or responses are stored - only metadata about the request.
    """

    __tablename__ = "ai_usage_events"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    input_tokens: Mapped[int] = mapped_column(nullable=False)
    output_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="completed")
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="ai_usage_events")
