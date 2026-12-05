"""Network CRM queries.

Follow-up reasons are computed from stored fields only. No model is involved,
so a recommendation can always be explained by the row it came from.
"""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import and_, delete, func, or_, select, tuple_
from sqlalchemy.orm import Session as DbSession

from app.db.models.network import Connection, ConnectionNote, ConnectionTag, Tag
from app.db.models.user import User
from app.errors import AppError
from app.services.tenancy import scoped

SortKey = Literal["name", "company", "last_contacted", "next_follow_up"]
StatusFilter = Literal["active", "archived", "all"]
FollowUpWindow = Literal["this_week", "next_7_days", "overdue"]

STALE_CONTACT_DAYS = 90


@dataclass(frozen=True)
class ReasonData:
    code: str
    detail: str | None = None
    days: int | None = None


@dataclass(frozen=True)
class FollowUp:
    connection: Connection
    reasons: tuple[ReasonData, ...]


def _encode_cursor(values: list[str]) -> str:
    payload = json.dumps(values, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def _decode_cursor(cursor: str, sort: SortKey) -> tuple[Any, ...]:
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
    except (binascii.Error, UnicodeError, ValueError) as exc:
        raise AppError(400, "invalid_cursor", "The pagination cursor is invalid.") from exc

    expected = 3 if sort in {"name", "company"} else 2
    if not isinstance(raw, list) or len(raw) != expected:
        raise AppError(400, "invalid_cursor", "The pagination cursor is invalid.")
    if not all(isinstance(value, str) for value in raw):
        raise AppError(400, "invalid_cursor", "The pagination cursor is invalid.")

    try:
        if sort in {"name", "company"}:
            return (raw[0], raw[1], uuid.UUID(raw[2]))
        return (date.fromisoformat(raw[0]), uuid.UUID(raw[1]))
    except ValueError as exc:
        raise AppError(400, "invalid_cursor", "The pagination cursor is invalid.") from exc


def _sort_columns(sort: SortKey) -> tuple[Any, ...]:
    if sort == "name":
        return (
            func.lower(Connection.last_name),
            func.lower(Connection.first_name),
            Connection.id,
        )
    if sort == "company":
        return (func.lower(Connection.company), func.lower(Connection.last_name), Connection.id)
    if sort == "last_contacted":
        return (func.coalesce(Connection.last_contacted_on, date.min), Connection.id)
    return (func.coalesce(Connection.next_follow_up_on, date.max), Connection.id)


def _cursor_values(connection: Connection, sort: SortKey) -> list[str]:
    if sort == "name":
        return [connection.last_name.lower(), connection.first_name.lower(), str(connection.id)]
    if sort == "company":
        return [connection.company.lower(), connection.last_name.lower(), str(connection.id)]
    if sort == "last_contacted":
        return [(connection.last_contacted_on or date.min).isoformat(), str(connection.id)]
    return [(connection.next_follow_up_on or date.max).isoformat(), str(connection.id)]


def list_connections(
    db: DbSession,
    user: User,
    *,
    q: str | None,
    tag: str | None,
    status: StatusFilter,
    sort: SortKey,
    limit: int,
    cursor: str | None,
) -> tuple[list[Connection], str | None]:
    stmt = scoped(Connection, user)
    if status != "all":
        stmt = stmt.where(Connection.status == status)

    if q:
        pattern = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Connection.first_name).like(pattern),
                func.lower(Connection.last_name).like(pattern),
                func.lower(Connection.company).like(pattern),
                func.lower(Connection.position).like(pattern),
            )
        )

    if tag:
        stmt = (
            stmt.join(
                ConnectionTag,
                and_(
                    ConnectionTag.connection_id == Connection.id,
                    ConnectionTag.user_id == user.id,
                ),
            )
            .join(Tag, and_(Tag.id == ConnectionTag.tag_id, Tag.user_id == user.id))
            .where(Tag.name_normalized == tag.strip().casefold())
        )

    columns = _sort_columns(sort)
    if cursor:
        stmt = stmt.where(tuple_(*columns) > tuple_(*_decode_cursor(cursor, sort)))

    rows = list(db.scalars(stmt.order_by(*columns).limit(limit + 1)).unique().all())
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = _encode_cursor(_cursor_values(rows[-1], sort))
    return rows, next_cursor


def tags_for(
    db: DbSession, user: User, connection_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[Tag]]:
    if not connection_ids:
        return {}
    rows = db.execute(
        select(ConnectionTag.connection_id, Tag)
        .join(Tag, and_(Tag.id == ConnectionTag.tag_id, Tag.user_id == user.id))
        .where(
            ConnectionTag.user_id == user.id,
            ConnectionTag.connection_id.in_(connection_ids),
        )
        .order_by(func.lower(Tag.name))
    ).all()
    grouped: dict[uuid.UUID, list[Tag]] = defaultdict(list)
    for connection_id, tag in rows:
        grouped[connection_id].append(tag)
    return dict(grouped)


def notes_for(db: DbSession, user: User, connection_id: uuid.UUID) -> list[ConnectionNote]:
    return list(
        db.scalars(
            select(ConnectionNote)
            .where(
                ConnectionNote.user_id == user.id,
                ConnectionNote.connection_id == connection_id,
            )
            .order_by(ConnectionNote.created_at, ConnectionNote.id)
        )
    )


def add_note(db: DbSession, user: User, connection: Connection, body: str) -> ConnectionNote:
    text = body.strip()
    if not text:
        raise AppError(422, "invalid_note", "Write something first.")
    note = ConnectionNote(user_id=user.id, connection_id=connection.id, body=text)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def set_connection_tags(
    db: DbSession, user: User, connection: Connection, tag_ids: Sequence[uuid.UUID]
) -> list[Tag]:
    unique_ids = list(dict.fromkeys(tag_ids))
    tags = list(db.scalars(scoped(Tag, user).where(Tag.id.in_(unique_ids)))) if unique_ids else []
    if len(tags) != len(unique_ids):
        # 404, never 403: a tag from another tenant must not be distinguishable
        # from a tag that does not exist.
        raise AppError(404, "not_found", "Not found.")

    db.execute(
        delete(ConnectionTag).where(
            ConnectionTag.user_id == user.id,
            ConnectionTag.connection_id == connection.id,
        )
    )
    for tag in tags:
        db.add(ConnectionTag(connection_id=connection.id, tag_id=tag.id, user_id=user.id))
    db.commit()
    return tags


def normalise_tag_name(name: str) -> tuple[str, str]:
    """Return (display, casefolded) for a tag name, rejecting junk."""
    display = " ".join(name.split())
    if not display:
        raise AppError(422, "invalid_tag_name", "Give the tag a name.")
    if any(ord(char) < 32 for char in display):
        raise AppError(422, "invalid_tag_name", "The tag name contains control characters.")
    return display, display.casefold()


def _window_bounds(window: FollowUpWindow, today: date) -> tuple[date | None, date]:
    if window == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if window == "next_7_days":
        return today, today + timedelta(days=6)
    return None, today - timedelta(days=1)


def _reasons(connection: Connection, tags: list[Tag], today: date) -> tuple[ReasonData, ...]:
    reasons: list[ReasonData] = []
    due = connection.next_follow_up_on
    if due is not None:
        if due < today:
            reasons.append(ReasonData("follow_up_overdue", due.isoformat(), (today - due).days))
        else:
            reasons.append(ReasonData("follow_up_due", due.isoformat()))

    if connection.last_contacted_on is None:
        reasons.append(ReasonData("never_contacted"))
    else:
        days = (today - connection.last_contacted_on).days
        if days >= STALE_CONTACT_DAYS:
            reasons.append(ReasonData("stale_contact", None, days))

    if tags:
        reasons.append(ReasonData("tagged", ", ".join(tag.name for tag in tags)))

    if connection.follow_up_note:
        reasons.append(ReasonData("note", connection.follow_up_note[:140]))

    if not reasons:  # pragma: no cover - a candidate always has at least one
        reasons.append(ReasonData("in_window"))
    return tuple(reasons)


def follow_ups(
    db: DbSession,
    user: User,
    *,
    window: FollowUpWindow,
    limit: int,
    today: date | None = None,
) -> list[FollowUp]:
    day = today or datetime.now(UTC).date()
    start, end = _window_bounds(window, day)
    stale_cutoff = day - timedelta(days=STALE_CONTACT_DAYS)

    if window == "overdue":
        due_filter = Connection.next_follow_up_on < day
    else:
        assert start is not None
        due_filter = and_(
            Connection.next_follow_up_on.is_not(None),
            Connection.next_follow_up_on >= start,
            Connection.next_follow_up_on <= end,
        )

    stmt = (
        scoped(Connection, user)
        .where(
            Connection.status == "active",
            or_(
                due_filter,
                and_(
                    Connection.next_follow_up_on.is_(None),
                    or_(
                        Connection.last_contacted_on.is_(None),
                        Connection.last_contacted_on < stale_cutoff,
                    ),
                ),
            ),
        )
        .order_by(
            Connection.next_follow_up_on.is_(None),
            Connection.next_follow_up_on,
            Connection.last_contacted_on.is_not(None),
            Connection.last_contacted_on,
            Connection.id,
        )
        .limit(limit)
    )
    connections = list(db.scalars(stmt).all())
    tag_map = tags_for(db, user, [connection.id for connection in connections])
    return [
        FollowUp(
            connection=connection,
            reasons=_reasons(connection, tag_map.get(connection.id, []), day),
        )
        for connection in connections
    ]
