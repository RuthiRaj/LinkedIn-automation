"""Outreach Drafter routes."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from fastapi import APIRouter

from app.deps import (
    CsrfProtected,
    DbDep,
    LLMProviderDep,
    RateLimitAiGeneration,
    RateLimitAiGenerationHourly,
    RateLimitAiGenerationIp,
    SecretBoxDep,
    SettingsDep,
    UserDep,
)
from app.errors import AppError
from app.schemas.outreach import (
    OutreachCreate,
    OutreachFollowUp,
    OutreachNote,
    OutreachOut,
    PaginatedOutreach,
)
from app.services.outreach import (
    count_outreach,
    delete_outreach,
    generate_outreach,
    get_outreach,
    list_outreach,
)

if TYPE_CHECKING:
    from app.db.models.outreach import OutreachDraft

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.post(
    "",
    response_model=OutreachOut,
    status_code=201,
    dependencies=[
        CsrfProtected,
        RateLimitAiGeneration,
        RateLimitAiGenerationHourly,
        RateLimitAiGenerationIp,
    ],
)
def create_outreach_route(
    payload: OutreachCreate,
    user: UserDep,
    db: DbDep,
    settings: SettingsDep,
    box: SecretBoxDep,
    provider: LLMProviderDep,
) -> OutreachOut:
    draft = generate_outreach(
        db,
        user,
        payload,
        settings=settings,
        box=box,
        provider=provider,
    )
    return _to_out(draft)


@router.get("", response_model=PaginatedOutreach)
def list_outreach_route(
    user: UserDep,
    db: DbDep,
    limit: int = 100,
    offset: int = 0,
) -> PaginatedOutreach:
    items = list_outreach(db, user, limit=limit, offset=offset)
    return PaginatedOutreach(
        total=count_outreach(db, user),
        items=[_to_out(item) for item in items],
    )


@router.get("/{outreach_id}", response_model=OutreachOut)
def get_outreach_route(
    outreach_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> OutreachOut:
    draft = get_outreach(db, user, outreach_id)
    if not draft:
        raise AppError(404, "not_found", "Outreach draft not found")
    return _to_out(draft)


@router.delete("/{outreach_id}", status_code=204, dependencies=[CsrfProtected])
def delete_outreach_route(
    outreach_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> None:
    if not delete_outreach(db, user, outreach_id):
        raise AppError(404, "not_found", "Outreach draft not found")


def _to_out(draft: OutreachDraft) -> OutreachOut:
    return OutreachOut(
        id=str(draft.id),
        person_name=draft.person_name,
        target_text=draft.target_text,
        goal=draft.goal,
        notes=[OutreachNote(**note) for note in draft.notes or []],
        follow_ups=[OutreachFollowUp(**item) for item in draft.follow_ups or []],
        generation_metadata=draft.generation_metadata or {},
        created_at=draft.created_at.isoformat(),
    )
