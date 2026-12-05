from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.sessions import (
    create_session,
    hash_token,
    resolve_session,
    revoke_session,
    revoke_user_sessions,
)
from app.db.models.user import AuthSession, User


def test_token_is_hashed_not_stored(db: Session, user: User, settings: Settings) -> None:
    _, raw = create_session(db, user, settings)

    stored = db.scalars(select(AuthSession.token_hash)).all()
    assert len(stored) == 1
    assert stored[0] == hash_token(raw)
    assert raw.encode() not in stored[0]


def test_resolve_returns_the_session(db: Session, user: User, settings: Settings) -> None:
    session, raw = create_session(db, user, settings)
    resolved = resolve_session(db, raw, settings)
    assert resolved is not None
    assert resolved.id == session.id
    assert resolved.user.id == user.id


def test_unknown_token_is_rejected(db: Session, settings: Settings) -> None:
    assert resolve_session(db, "not-a-real-token", settings) is None


def test_expired_session_is_deleted(db: Session, user: User, settings: Settings) -> None:
    session, raw = create_session(db, user, settings)
    session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()

    assert resolve_session(db, raw, settings) is None
    assert db.get(AuthSession, session.id) is None


def test_absolute_deadline_wins_over_sliding_expiry(
    db: Session, user: User, settings: Settings
) -> None:
    session, raw = create_session(db, user, settings)
    session.created_at = datetime.now(UTC) - timedelta(days=settings.session_absolute_ttl_days + 1)
    session.expires_at = datetime.now(UTC) + timedelta(days=10)
    db.commit()

    assert resolve_session(db, raw, settings) is None


def test_revoke_session_invalidates_cookie(db: Session, user: User, settings: Settings) -> None:
    session, raw = create_session(db, user, settings)
    revoke_session(db, session)
    assert resolve_session(db, raw, settings) is None


def test_revoke_user_sessions_removes_all(db: Session, user: User, settings: Settings) -> None:
    first, first_raw = create_session(db, user, settings)
    second, second_raw = create_session(db, user, settings)
    revoke_user_sessions(db, user.id)

    assert db.get(AuthSession, first.id) is None
    assert db.get(AuthSession, second.id) is None
    assert resolve_session(db, first_raw, settings) is None
    assert resolve_session(db, second_raw, settings) is None


@pytest.mark.parametrize("ttl,absolute", [(30, 29)])
def test_settings_reject_inverted_ttls(settings: Settings, ttl: int, absolute: int) -> None:
    with pytest.raises(ValueError, match="SESSION_ABSOLUTE_TTL_DAYS"):
        Settings(
            _env_file=None,
            environment="test",
            encryption_key=settings.encryption_key,
            session_ttl_days=ttl,
            session_absolute_ttl_days=absolute,
        )


def test_cookie_outlives_the_inactivity_window(user: User, settings: Settings) -> None:
    """The browser must keep the cookie for the absolute lifetime.

    The server enforces the 30-day inactivity window; a cookie capped at 30
    days would log an active daily user out on day 30 while the row is valid.
    """
    from fastapi import Response

    from app.core.sessions import set_session_cookie

    response = Response()
    set_session_cookie(response, settings, "raw-token")

    assert (
        f"Max-Age={settings.session_absolute_ttl_days * 24 * 3600}"
        in response.headers["set-cookie"]
    )


def test_production_cookie_carries_every_hardening_flag() -> None:
    from cryptography.fernet import Fernet
    from fastapi import Response

    from app.core.sessions import set_session_cookie

    prod = Settings(
        _env_file=None,
        environment="prod",
        encryption_key=Fernet.generate_key().decode(),
        database_url="sqlite+pysqlite:///:memory:",
        app_base_url="https://app.example.test",
        api_base_url="https://api.example.test",
        allowed_origins="https://app.example.test",
        linkedin_client_id="id",
        linkedin_client_secret="secret",
        linkedin_redirect_uri="https://api.example.test/api/v1/auth/linkedin/callback",
    )
    response = Response()
    set_session_cookie(response, prod, "raw-token")

    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-lc_session=")
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "Path=/" in cookie
    assert "SameSite=lax" in cookie
    assert "Domain=" not in cookie


def test_abandoned_sessions_are_pruned(db: Session, user: User, settings: Settings) -> None:
    from app.core.sessions import prune_expired_sessions

    expired, _ = create_session(db, user, settings)
    live, _ = create_session(db, user, settings)
    expired.expires_at = datetime.now(UTC) - timedelta(days=1)
    db.commit()

    removed = prune_expired_sessions(db, user_id=user.id)

    assert removed == 1
    assert db.get(AuthSession, expired.id) is None
    assert db.get(AuthSession, live.id) is not None
