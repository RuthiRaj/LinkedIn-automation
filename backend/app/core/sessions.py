"""Session creation, resolution and revocation.

A session is a 256-bit random cookie value. Only its SHA-256 lives in the
database, so a database dump cannot be replayed as a login.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.config import Settings
from app.db.models.user import AuthSession, User

TOKEN_BYTES = 32
#: Don't write on every request just to bump last_seen.
TOUCH_INTERVAL = timedelta(hours=1)


def now() -> datetime:
    return datetime.now(UTC)


def as_aware(value: datetime) -> datetime:
    """SQLite drops tzinfo; normalise before comparing."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def create_session(
    db: DbSession,
    user: User,
    settings: Settings,
    *,
    ip_hash: bytes | None = None,
    user_agent: str | None = None,
) -> tuple[AuthSession, str]:
    # Opportunistic sweep: abandoned sessions are otherwise never deleted,
    # because their cookie never comes back to trigger the check below.
    prune_expired_sessions(db, user_id=user.id)
    raw_token = secrets.token_urlsafe(TOKEN_BYTES)
    created = now()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        csrf_secret=secrets.token_bytes(32),
        created_at=created,
        last_seen_at=created,
        expires_at=created + timedelta(days=settings.session_ttl_days),
        ip_hash=ip_hash,
        user_agent=(user_agent or "")[:256] or None,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session, raw_token


def resolve_session(db: DbSession, raw_token: str, settings: Settings) -> AuthSession | None:
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token)))
    if session is None:
        return None

    current = now()
    expires_at = as_aware(session.expires_at)
    absolute_deadline = as_aware(session.created_at) + timedelta(
        days=settings.session_absolute_ttl_days
    )
    if current >= expires_at or current >= absolute_deadline:
        db.delete(session)
        db.commit()
        return None

    if current - as_aware(session.last_seen_at) > TOUCH_INTERVAL:
        session.last_seen_at = current
        # Sliding expiry, capped by the absolute deadline.
        sliding = current + timedelta(days=settings.session_ttl_days)
        session.expires_at = min(sliding, absolute_deadline)
        db.commit()

    return session


def revoke_session(db: DbSession, session: AuthSession) -> None:
    db.delete(session)
    db.commit()


def revoke_user_sessions(db: DbSession, user_id: uuid.UUID) -> None:
    for session in db.scalars(select(AuthSession).where(AuthSession.user_id == user_id)):
        db.delete(session)
    db.commit()


def prune_expired_sessions(db: DbSession, *, user_id: uuid.UUID | None = None) -> int:
    """Delete sessions past their expiry, optionally for one member.

    Kept in Python rather than SQL so the comparison is timezone-correct on
    SQLite, where stored datetimes come back naive. The global cleanup job
    (Phase 5) calls it without a `user_id` in bounded batches.
    """
    statement = select(AuthSession)
    if user_id is not None:
        statement = statement.where(AuthSession.user_id == user_id)
    current = now()
    removed = 0
    for session in db.scalars(statement):
        if as_aware(session.expires_at) < current:
            db.delete(session)
            removed += 1
    if removed:
        db.commit()
    return removed


def set_session_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=raw_token,
        # The server enforces the 30-day inactivity window; the cookie must
        # outlive it or an active user is logged out on day 30 regardless.
        max_age=settings.session_absolute_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
