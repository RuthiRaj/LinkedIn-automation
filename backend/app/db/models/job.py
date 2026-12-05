"""Job Tracker tables for profile-based resume/cover letter generation.

Phase 3: Job Tracker (kanban states, profile-based generation, explicit gaps
for missing skills, artifact versioning, gap detection test).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class JobStatus(str):
    """Job application status enum."""

    SAVED = "saved"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Job application tracking with kanban status."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_jobs_id_user"),
        CheckConstraint(
            "status IN ('saved', 'applied', 'interview', 'offer', 'rejected')",
            name="ck_jobs_status",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="saved", nullable=False)
    role_title: Mapped[str] = mapped_column(String(256), nullable=False)
    company: Mapped[str] = mapped_column(String(256), nullable=False)
    location: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    jd_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(default=0, nullable=False)

    # Extracted from JD (populated when extract=true on creation)
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    seniority: Mapped[str] = mapped_column(String(32), default="")
    years: Mapped[int | None] = mapped_column(nullable=True)
    comp_hints: Mapped[list[str]] = mapped_column(JSON, default=list)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)

    user: Mapped[User] = relationship(back_populates="jobs")
    artifacts: Mapped[list[JobArtifact]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class JobArtifact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned artifact (resume bullets or cover letter) for a job."""

    __tablename__ = "job_artifacts"
    __table_args__ = (
        UniqueConstraint("id", "job_id", name="uq_job_artifacts_id_job"),
        CheckConstraint(
            "kind IN ('resume_bullets', 'cover_letter', 'interview_prep')",
            name="ck_job_artifacts_kind",
        ),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    gaps: Mapped[list[str]] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    generation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    job: Mapped[Job] = relationship(back_populates="artifacts")
    user: Mapped[User] = relationship()


class UserProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """User's stored profile for AI generation."""

    __tablename__ = "user_profiles"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_profiles_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    experience: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    education: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    achievements: Mapped[list[str]] = mapped_column(JSON, default=list)
    linkedin_url: Mapped[str] = mapped_column(String(512), default="")
    portfolio_url: Mapped[str] = mapped_column(String(512), default="")

    user: Mapped[User] = relationship(back_populates="profile")
