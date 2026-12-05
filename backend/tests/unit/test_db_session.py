from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.crypto import SecretBox
from app.core.sessions import create_session
from app.db.models.user import AuthSession, OAuthCredential, User
from app.db.session import normalise_url
from app.services.accounts import store_linkedin_credential
from app.services.linkedin_oauth import LinkedInToken


@pytest.mark.parametrize(
    "given,expected",
    [
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite+pysqlite:///:memory:", "sqlite+pysqlite:///:memory:"),
    ],
)
def test_provider_urls_are_normalised(given: str, expected: str) -> None:
    assert normalise_url(given) == expected


def test_deleting_a_member_cascades_on_sqlite(
    db: Session, user: User, box: SecretBox, settings: Settings
) -> None:
    """SQLite ignores ON DELETE CASCADE unless PRAGMA foreign_keys is on.

    Phase 2 account deletion relies on this, so the dev dialect must behave
    like Postgres rather than silently orphaning rows.
    """
    store_linkedin_credential(db, user, LinkedInToken(access_token="AQV-cascade"), box)
    create_session(db, user, settings)

    db.delete(user)
    db.commit()

    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(AuthSession)) == 0
    assert db.scalar(select(func.count()).select_from(OAuthCredential)) == 0
