"""Tenant isolation, proven rather than assumed.

Phase 1 has a single tenant-owned table (`oauth_credentials`) plus the session
table. The matrix grows with every phase; the point is that a test exists that
fails when isolation breaks.

Note: these tests deliberately do not use `with TestClient(...)`, because app
shutdown disposes the engine and would drop the in-memory database before the
assertions run.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.user import OAuthCredential, User
from tests.conftest import FakeLinkedIn
from tests.integration.test_auth_flow import complete_login


def test_two_members_get_two_accounts(app: Any, fake_linkedin: FakeLinkedIn, db: Session) -> None:
    first = TestClient(app)
    second = TestClient(app)

    complete_login(first, fake_linkedin)
    fake_linkedin.sub = "fake-sub-2"
    fake_linkedin.email = "second@example.test"
    complete_login(second, fake_linkedin)

    assert first.get("/api/v1/auth/me").json()["user"]["email"] == "member@example.test"
    assert second.get("/api/v1/auth/me").json()["user"]["email"] == "second@example.test"

    users = db.scalars(select(User).order_by(User.email)).all()
    assert [user.email for user in users] == ["member@example.test", "second@example.test"]


def test_credentials_are_never_shared_between_members(
    app: Any, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    first = TestClient(app)
    second = TestClient(app)

    complete_login(first, fake_linkedin)
    fake_linkedin.sub = "fake-sub-2"
    complete_login(second, fake_linkedin)

    credentials = db.scalars(select(OAuthCredential)).all()
    assert len(credentials) == 2
    assert len({credential.user_id for credential in credentials}) == 2


def test_signing_out_one_member_does_not_sign_out_the_other(
    app: Any, fake_linkedin: FakeLinkedIn
) -> None:
    first = TestClient(app)
    second = TestClient(app)

    complete_login(first, fake_linkedin)
    fake_linkedin.sub = "fake-sub-2"
    complete_login(second, fake_linkedin)

    token = first.get("/api/v1/auth/me").json()["csrf_token"]
    assert first.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token}).status_code == 204

    assert first.get("/api/v1/auth/me").status_code == 401
    assert second.get("/api/v1/auth/me").status_code == 200


def test_a_csrf_token_from_another_session_is_rejected(
    app: Any, fake_linkedin: FakeLinkedIn
) -> None:
    first = TestClient(app)
    second = TestClient(app)

    complete_login(first, fake_linkedin)
    fake_linkedin.sub = "fake-sub-2"
    complete_login(second, fake_linkedin)

    stolen = second.get("/api/v1/auth/me").json()["csrf_token"]
    response = first.post("/api/v1/auth/logout", headers={"X-CSRF-Token": stolen})

    assert response.status_code == 403
    assert first.get("/api/v1/auth/me").status_code == 200


def test_email_already_owned_is_not_reassigned(
    app: Any, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    """A second LinkedIn identity claiming a known email must not take it over."""
    client = TestClient(app)

    complete_login(client, fake_linkedin)
    fake_linkedin.sub = "fake-sub-2"
    complete_login(client, fake_linkedin)

    users = {user.linkedin_sub: user.email for user in db.scalars(select(User))}
    assert users == {"fake-sub-1": "member@example.test", "fake-sub-2": None}
