"""Outreach Drafter schemas."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

MAX_TARGET_CHARS = 20_000
MAX_GOAL_CHARS = 500
MAX_PERSON_NAME_CHARS = 200
MAX_NOTE_CHARS = 300
MAX_FOLLOW_UP_CHARS = 1_000

OutreachAngle = Literal["shared_context", "specific_compliment", "direct_ask"]
OutreachStep = Annotated[int, Field(ge=1, le=3)]


class OutreachCreate(BaseModel):
    """Pasted person text plus the member's goal. Both are untrusted data."""

    person_name: str = Field(default="", max_length=MAX_PERSON_NAME_CHARS)
    target_text: str = Field(..., min_length=1, max_length=MAX_TARGET_CHARS)
    goal: str = Field(default="", max_length=MAX_GOAL_CHARS)


class OutreachNote(BaseModel):
    angle: OutreachAngle
    text: str = Field(..., min_length=1, max_length=MAX_NOTE_CHARS)


class OutreachFollowUp(BaseModel):
    step: OutreachStep
    text: str = Field(..., min_length=1, max_length=MAX_FOLLOW_UP_CHARS)


class OutreachOut(BaseModel):
    id: str
    person_name: str
    target_text: str
    goal: str
    notes: list[OutreachNote]
    follow_ups: list[OutreachFollowUp]
    generation_metadata: dict[str, Any]
    created_at: str


class PaginatedOutreach(BaseModel):
    total: int
    items: list[OutreachOut]
