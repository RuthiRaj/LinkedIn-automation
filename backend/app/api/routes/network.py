"""Network CRM routes.

Only the routes Phase 2 needs. Every mutation requires CSRF; every ID route
resolves through `get_or_404`, so another tenant's row is a 404, never a 403.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from fastapi import APIRouter, File, Query, Response, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session as DbSession

from app.db.models.network import Connection, Import, Tag
from app.db.models.user import User
from app.deps import CsrfProtected, DbDep, RateLimitCsvImport, SettingsDep, UserDep
from app.errors import AppError
from app.schemas.network import (
    ConnectionDetailOut,
    ConnectionListOut,
    ConnectionOut,
    ConnectionPatch,
    FollowUpListOut,
    FollowUpOut,
    FollowUpReason,
    FollowUpWindow,
    ImportOut,
    NoteCreate,
    NoteOut,
    SortKey,
    StatusFilter,
    TagCreate,
    TagIds,
    TagOut,
    TagPatch,
)
from app.services.csv_import import import_connections, import_out_dict
from app.services.network import (
    add_note,
    follow_ups,
    list_connections,
    normalise_tag_name,
    notes_for,
    set_connection_tags,
    tags_for,
)
from app.services.tenancy import get_or_404, scoped

router = APIRouter(tags=["network"])


def _connection_out(connection: Connection, tags: Sequence[Tag]) -> ConnectionOut:
    return ConnectionOut(
        id=connection.id,
        first_name=connection.first_name,
        last_name=connection.last_name,
        company=connection.company,
        position=connection.position,
        linkedin_url=connection.linkedin_url,
        email=connection.email,
        connected_on=connection.connected_on,
        status=connection.status,
        last_contacted_on=connection.last_contacted_on,
        next_follow_up_on=connection.next_follow_up_on,
        follow_up_note=connection.follow_up_note,
        tags=[TagOut.model_validate(tag) for tag in tags],
    )


def _detail_out(db: DbSession, user: User, connection: Connection) -> ConnectionDetailOut:
    tags = tags_for(db, user, [connection.id]).get(connection.id, [])
    base = _connection_out(connection, tags)
    return ConnectionDetailOut(
        **base.model_dump(),
        notes=[NoteOut.model_validate(note) for note in notes_for(db, user, connection.id)],
    )


@router.post(
    "/connections/import",
    response_model=ImportOut,
    status_code=201,
    dependencies=[CsrfProtected, RateLimitCsvImport],
)
def import_connections_route(
    user: UserDep,
    db: DbDep,
    settings: SettingsDep,
    file: UploadFile = File(...),
) -> ImportOut:
    # Read at most one byte past the limit: enough to reject without buffering
    # an arbitrarily large upload in memory.
    data = file.file.read(settings.max_import_bytes + 1)
    record = import_connections(
        db,
        user,
        filename=file.filename or "connections.csv",
        content_type=file.content_type,
        data=data,
        max_bytes=settings.max_import_bytes,
        max_rows=settings.max_import_rows,
    )
    return ImportOut.model_validate(import_out_dict(record))


@router.get("/connections", response_model=ConnectionListOut)
def list_connections_route(
    user: UserDep,
    db: DbDep,
    q: str | None = Query(default=None, max_length=100),
    tag: str | None = Query(default=None, max_length=40),
    status: StatusFilter = Query(default="active"),
    sort: SortKey = Query(default="name"),
    limit: int = Query(default=25, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=512),
) -> ConnectionListOut:
    rows, next_cursor = list_connections(
        db, user, q=q, tag=tag, status=status, sort=sort, limit=limit, cursor=cursor
    )
    tag_map = tags_for(db, user, [row.id for row in rows])
    return ConnectionListOut(
        items=[_connection_out(row, tag_map.get(row.id, [])) for row in rows],
        next_cursor=next_cursor,
    )


# Declared before `/connections/{connection_id}` so the literal path wins.
@router.get("/connections/follow-ups", response_model=FollowUpListOut)
def follow_ups_route(
    user: UserDep,
    db: DbDep,
    window: FollowUpWindow = Query(default="this_week"),
    limit: int = Query(default=20, ge=1, le=50),
) -> FollowUpListOut:
    items = follow_ups(db, user, window=window, limit=limit)
    tag_map = tags_for(db, user, [item.connection.id for item in items])
    return FollowUpListOut(
        window=window,
        items=[
            FollowUpOut(
                connection=_connection_out(item.connection, tag_map.get(item.connection.id, [])),
                reasons=[
                    FollowUpReason(code=reason.code, detail=reason.detail, days=reason.days)
                    for reason in item.reasons
                ],
            )
            for item in items
        ],
    )


@router.get("/connections/{connection_id}", response_model=ConnectionDetailOut)
def get_connection(connection_id: uuid.UUID, user: UserDep, db: DbDep) -> ConnectionDetailOut:
    connection = get_or_404(db, Connection, user, connection_id)
    return _detail_out(db, user, connection)


@router.patch(
    "/connections/{connection_id}",
    response_model=ConnectionDetailOut,
    dependencies=[CsrfProtected],
)
def patch_connection(
    connection_id: uuid.UUID,
    payload: ConnectionPatch,
    user: UserDep,
    db: DbDep,
) -> ConnectionDetailOut:
    connection = get_or_404(db, Connection, user, connection_id)
    fields = payload.model_dump(exclude_unset=True)

    if "follow_up_note" in fields:
        note = fields["follow_up_note"]
        connection.follow_up_note = (str(note).strip() or None) if note is not None else None
    if "last_contacted_on" in fields:
        connection.last_contacted_on = fields["last_contacted_on"]
    if "next_follow_up_on" in fields:
        connection.next_follow_up_on = fields["next_follow_up_on"]
    if "status" in fields and fields["status"] is not None:
        connection.status = str(fields["status"])

    db.commit()
    db.refresh(connection)
    return _detail_out(db, user, connection)


@router.delete("/connections/{connection_id}", status_code=204, dependencies=[CsrfProtected])
def delete_connection(connection_id: uuid.UUID, user: UserDep, db: DbDep) -> Response:
    connection = get_or_404(db, Connection, user, connection_id)
    db.delete(connection)
    db.commit()
    return Response(status_code=204)


@router.get("/connections/{connection_id}/notes", response_model=list[NoteOut])
def list_notes(connection_id: uuid.UUID, user: UserDep, db: DbDep) -> list[NoteOut]:
    connection = get_or_404(db, Connection, user, connection_id)
    return [NoteOut.model_validate(note) for note in notes_for(db, user, connection.id)]


@router.post(
    "/connections/{connection_id}/notes",
    response_model=NoteOut,
    status_code=201,
    dependencies=[CsrfProtected],
)
def create_note(connection_id: uuid.UUID, payload: NoteCreate, user: UserDep, db: DbDep) -> NoteOut:
    connection = get_or_404(db, Connection, user, connection_id)
    return NoteOut.model_validate(add_note(db, user, connection, payload.body))


@router.put(
    "/connections/{connection_id}/tags",
    response_model=list[TagOut],
    dependencies=[CsrfProtected],
)
def put_connection_tags(
    connection_id: uuid.UUID, payload: TagIds, user: UserDep, db: DbDep
) -> list[TagOut]:
    connection = get_or_404(db, Connection, user, connection_id)
    tags = set_connection_tags(db, user, connection, payload.tag_ids)
    return [TagOut.model_validate(tag) for tag in tags]


@router.get("/imports", response_model=list[ImportOut])
def list_imports(user: UserDep, db: DbDep) -> list[ImportOut]:
    records = db.scalars(
        scoped(Import, user).order_by(Import.created_at.desc(), Import.id).limit(100)
    )
    return [ImportOut.model_validate(import_out_dict(record)) for record in records]


@router.delete("/imports/{import_id}", status_code=204, dependencies=[CsrfProtected])
def delete_import(import_id: uuid.UUID, user: UserDep, db: DbDep) -> Response:
    record = get_or_404(db, Import, user, import_id)
    db.delete(record)
    db.commit()
    return Response(status_code=204)


@router.get("/tags", response_model=list[TagOut])
def list_tags(user: UserDep, db: DbDep) -> list[TagOut]:
    tags = db.scalars(scoped(Tag, user).order_by(func.lower(Tag.name), Tag.id))
    return [TagOut.model_validate(tag) for tag in tags]


@router.post("/tags", response_model=TagOut, status_code=201, dependencies=[CsrfProtected])
def create_tag(payload: TagCreate, user: UserDep, db: DbDep) -> TagOut:
    display, normalized = normalise_tag_name(payload.name)
    existing = db.scalar(scoped(Tag, user).where(Tag.name_normalized == normalized))
    if existing is not None:
        raise AppError(409, "tag_exists", "You already have a tag with that name.")
    tag = Tag(
        user_id=user.id,
        name=display,
        name_normalized=normalized,
        color=payload.color or "#64748b",
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return TagOut.model_validate(tag)


@router.patch("/tags/{tag_id}", response_model=TagOut, dependencies=[CsrfProtected])
def patch_tag(tag_id: uuid.UUID, payload: TagPatch, user: UserDep, db: DbDep) -> TagOut:
    tag = get_or_404(db, Tag, user, tag_id)
    if payload.name is not None:
        display, normalized = normalise_tag_name(payload.name)
        conflict = db.scalar(
            scoped(Tag, user).where(Tag.name_normalized == normalized, Tag.id != tag.id)
        )
        if conflict is not None:
            raise AppError(409, "tag_exists", "You already have a tag with that name.")
        tag.name = display
        tag.name_normalized = normalized
    if payload.color is not None:
        tag.color = payload.color
    db.commit()
    db.refresh(tag)
    return TagOut.model_validate(tag)


@router.delete("/tags/{tag_id}", status_code=204, dependencies=[CsrfProtected])
def delete_tag(tag_id: uuid.UUID, user: UserDep, db: DbDep) -> Response:
    tag = get_or_404(db, Tag, user, tag_id)
    db.delete(tag)
    db.commit()
    return Response(status_code=204)
