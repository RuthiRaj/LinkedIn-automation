from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.sessions import TOUCH_INTERVAL, as_aware, create_session, now, resolve_session
from app.db.models.user import User


def test_sliding_expiry_moves_forward_after_a_quiet_period(
    db: Session, user: User, settings: Settings
) -> None:
    session, raw = create_session(db, user, settings)
    stale = now() - TOUCH_INTERVAL - TOUCH_INTERVAL
    session.last_seen_at = stale
    session.expires_at = now() + timedelta(hours=1)
    db.commit()

    resolved = resolve_session(db, raw, settings)

    assert resolved is not None
    assert as_aware(resolved.last_seen_at) > stale
    assert as_aware(resolved.expires_at) > now() + timedelta(hours=1)


def test_expiry_never_exceeds_the_absolute_deadline(
    db: Session, user: User, settings: Settings
) -> None:
    session, raw = create_session(db, user, settings)
    age = timedelta(days=settings.session_absolute_ttl_days - 1)
    session.created_at = now() - age
    session.last_seen_at = now() - TOUCH_INTERVAL - timedelta(minutes=1)
    session.expires_at = now() + timedelta(hours=1)
    db.commit()

    resolved = resolve_session(db, raw, settings)

    assert resolved is not None
    deadline = session.created_at + timedelta(days=settings.session_absolute_ttl_days)
    assert as_aware(resolved.expires_at) <= as_aware(deadline)
    assert as_aware(resolved.expires_at) < now() + timedelta(days=settings.session_ttl_days)
