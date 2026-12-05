"""Network CRM request/response models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ConnectionStatus = Literal["active", "archived"]
StatusFilter = Literal["active", "archived", "all"]
SortKey = Literal["name", "company", "last_contacted", "next_follow_up"]
FollowUpWindow = Literal["this_week", "next_7_days", "overdue"]


class ImportErrorOut(BaseModel):
    row: str
    reason: str


class ImportOut(BaseModel):
    id: uuid.UUID
    filename: str
    byte_size: int
    total_rows: int
    imported_count: int
    duplicate_count: int
    skipped_count: int
    errors: list[ImportErrorOut] = Field(default_factory=list)
    warning_count: int = 0
    created_at: datetime


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    body: str
    created_at: datetime


class ConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: str
    last_name: str
    company: str
    position: str
    linkedin_url: str | None
    email: str | None
    connected_on: date | None
    status: str
    last_contacted_on: date | None
    next_follow_up_on: date | None
    follow_up_note: str | None
    tags: list[TagOut] = Field(default_factory=list)


class ConnectionDetailOut(ConnectionOut):
    notes: list[NoteOut] = Field(default_factory=list)


class ConnectionListOut(BaseModel):
    items: list[ConnectionOut]
    next_cursor: str | None = None


class FollowUpReason(BaseModel):
    code: str
    detail: str | None = None
    days: int | None = None


class FollowUpOut(BaseModel):
    connection: ConnectionOut
    reasons: list[FollowUpReason]


class FollowUpListOut(BaseModel):
    window: str
    items: list[FollowUpOut]


class ConnectionPatch(BaseModel):
    last_contacted_on: date | None = None
    next_follow_up_on: date | None = None
    follow_up_note: str | None = Field(default=None, max_length=500)
    status: ConnectionStatus | None = None


class NoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class TagPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class TagIds(BaseModel):
    tag_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
