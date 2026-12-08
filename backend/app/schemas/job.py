"""Job Tracker schemas.

Phase 3: Kanban states, profile-based generation, explicit gaps for missing skills,
artifact versioning.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from pydantic import BaseModel, Field

MAX_JD_CHARS = 50_000
MAX_SUMMARY_CHARS = 10_000
MAX_SKILL_CHARS = 100
MAX_PROFILE_LIST_ITEMS = 100

Skill = Annotated[str, Field(max_length=MAX_SKILL_CHARS)]


class JobBase(BaseModel):
    model_config = {"from_attributes": True}
    role_title: str = Field(..., min_length=1, max_length=256)
    company: str = Field(..., min_length=1, max_length=256)
    location: str = Field(default="", max_length=256)
    employment_type: str = Field(default="", max_length=32)
    status: str = Field(default="saved", pattern="^(saved|applied|interview|offer|rejected)$")
    jd_text: str = Field(default="", max_length=MAX_JD_CHARS)
    extract: bool = Field(default=False, description="Extract skills/seniority from JD on create")


class JobCreate(JobBase):
    pass


class JobPatch(BaseModel):
    role_title: str | None = Field(None, min_length=1, max_length=256)
    company: str | None = Field(None, min_length=1, max_length=256)
    location: str | None = Field(None, max_length=256)
    employment_type: str | None = Field(None, max_length=32)
    jd_text: str | None = Field(None, max_length=MAX_JD_CHARS)
    status: str | None = Field(None, pattern="^(saved|applied|interview|offer|rejected)$")
    sort_order: int | None = None
    extract: bool | None = Field(None, description="Re-extract skills from JD if True")


class JobOut(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    role_title: str
    company: str
    location: str
    employment_type: str
    status: str
    sort_order: int
    skills: list[str] = Field(default_factory=list)
    seniority: str = Field(default="")
    years: int | None = None
    comp_hints: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class PaginatedJobs(BaseModel):
    total: int
    items: list[JobOut]


class JobDetailOut(JobOut):
    jd_text: str
    artifacts: list[JobArtifactOut]


class JobArtifactOut(BaseModel):
    id: str
    job_id: str
    kind: str
    type: str  # Will be set from kind
    content: str
    gaps: list[str] = Field(default_factory=list)
    gaps_detected: list[str] = Field(default_factory=list)  # Explicit field for detected gaps
    version: int
    generation_metadata: dict[str, Any]
    created_at: str

    model_config = {"from_attributes": True}


class JobArtifactGenerate(BaseModel):
    model_config = {"populate_by_name": True}
    # Accept 'type' in JSON payload, map to 'kind' internally
    kind: str = Field(..., alias="type", pattern="^(resume_bullets|cover_letter|interview_prep)$")
    profile_id: uuid.UUID | None = Field(
        default=None, description="Use user's default profile if None"
    )


class PaginatedArtifacts(BaseModel):
    total: int
    items: list[JobArtifactOut]


class UserProfileCreate(BaseModel):
    summary: str | None = Field(default=None, max_length=MAX_SUMMARY_CHARS)
    skills: list[Skill] = Field(default_factory=list, max_length=MAX_PROFILE_LIST_ITEMS)
    experience: list[dict[str, Any]] = Field(
        default_factory=list, max_length=MAX_PROFILE_LIST_ITEMS
    )
    education: list[dict[str, Any]] = Field(
        default_factory=list, max_length=MAX_PROFILE_LIST_ITEMS
    )
    achievements: list[Skill] = Field(
        default_factory=list, max_length=MAX_PROFILE_LIST_ITEMS
    )
    linkedin_url: str = Field(default="", max_length=512)
    portfolio_url: str = Field(default="", max_length=512)


class UserProfileOut(BaseModel):
    id: str
    summary: str
    skills: list[str]
    experience: list[dict[str, Any]]
    education: list[dict[str, Any]]
    achievements: list[str]
    linkedin_url: str
    portfolio_url: str
    created_at: str
    updated_at: str
