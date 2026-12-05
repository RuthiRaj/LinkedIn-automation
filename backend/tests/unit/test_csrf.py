from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.csrf import csrf_token, verify_csrf
from app.core.sessions import create_session
from app.db.models.user import User


def test_token_is_stable_for_a_session(db: Session, user: User, settings: Settings) -> None:
    session, _ = create_session(db, user, settings)
    assert csrf_token(session) == csrf_token(session)


def test_tokens_differ_between_sessions(db: Session, user: User, settings: Settings) -> None:
    first, _ = create_session(db, user, settings)
    second, _ = create_session(db, user, settings)
    assert csrf_token(first) != csrf_token(second)


def test_verify_accepts_the_issued_token(db: Session, user: User, settings: Settings) -> None:
    session, _ = create_session(db, user, settings)
    assert verify_csrf(session, csrf_token(session)) is True


def test_verify_rejects_missing_and_wrong_tokens(
    db: Session, user: User, settings: Settings
) -> None:
    session, _ = create_session(db, user, settings)
    other, _ = create_session(db, user, settings)
    assert verify_csrf(session, None) is False
    assert verify_csrf(session, "") is False
    assert verify_csrf(session, csrf_token(other)) is False
