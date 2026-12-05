from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.user import AuthSession, OAuthCredential, User
from tests.conftest import FakeLinkedIn

CALLBACK = "/api/v1/auth/linkedin/callback"


def begin_login(client: TestClient) -> str:
    """Hit the authorize route and return the `state` it generated."""
    response = client.get("/api/v1/auth/linkedin/authorize", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("https://www.linkedin.com/oauth/v2/authorization?")
    return str(parse_qs(urlparse(location).query)["state"][0])


def complete_login(client: TestClient, fake: FakeLinkedIn, **overrides: str) -> Any:
    state = overrides.pop("state", None) or begin_login(client)
    params = {"code": "fake-auth-code", "state": state, **overrides}
    return client.get(CALLBACK, params=params, follow_redirects=False)


def test_authorize_redirects_with_exact_parameters(client: TestClient) -> None:
    response = client.get("/api/v1/auth/linkedin/authorize", follow_redirects=False)
    assert response.status_code == 302

    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["test-client-id"]
    assert query["redirect_uri"] == ["http://localhost:8000/api/v1/auth/linkedin/callback"]
    assert query["scope"] == ["openid profile email"]
    assert len(query["state"][0]) >= 32

    cookie = response.headers["set-cookie"]
    assert "lc_oauth_state=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie.lower() or "samesite=lax" in cookie.lower()


def test_authorize_is_refused_when_linkedin_is_not_configured(client: TestClient, app: Any) -> None:
    app.state.settings.linkedin_client_id = ""
    response = client.get("/api/v1/auth/linkedin/authorize", follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["title"] == "linkedin_not_configured"


def test_callback_creates_user_session_and_encrypted_credential(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    response = complete_login(client, fake_linkedin)

    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/app"
    assert "lc_session=" in response.headers["set-cookie"]

    user = db.scalar(select(User).where(User.linkedin_sub == fake_linkedin.sub))
    assert user is not None
    assert user.email == fake_linkedin.email
    assert user.name == fake_linkedin.name
    assert user.last_login_at is not None

    credential = db.scalar(select(OAuthCredential).where(OAuthCredential.user_id == user.id))
    assert credential is not None
    assert credential.access_token_enc != b"AQV-fake-access-token"
    assert b"AQV-fake-access-token" not in credential.access_token_enc
    assert credential.token_expires_at is not None


def test_session_cookie_is_hardened(client: TestClient, fake_linkedin: FakeLinkedIn) -> None:
    response = complete_login(client, fake_linkedin)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    # secure=False is correct only because this is the dev/test environment.
    assert "secure" not in cookie.split(";")[0]


def test_callback_rejects_a_mismatched_state(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    begin_login(client)
    response = client.get(
        CALLBACK,
        params={"code": "fake-auth-code", "state": "attacker-state"},
        follow_redirects=False,
    )

    # The callback is a browser navigation: it must land on the SPA, not on a
    # raw problem+json page.
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=invalid_state"
    assert 'lc_oauth_state=""' in response.headers["set-cookie"]
    assert db.scalar(select(User)) is None
    assert fake_linkedin.calls == []


def test_callback_rejects_a_missing_state_cookie(
    client: TestClient, fake_linkedin: FakeLinkedIn
) -> None:
    response = client.get(
        CALLBACK, params={"code": "fake-auth-code", "state": "anything"}, follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=invalid_state"


def test_callback_handles_non_ascii_state_without_a_500(
    client: TestClient, fake_linkedin: FakeLinkedIn
) -> None:
    begin_login(client)
    response = client.get(
        CALLBACK,
        params={"code": "fake-auth-code", "state": "ü"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=invalid_state"


def test_callback_surfaces_a_linkedin_error_as_a_login_redirect(
    client: TestClient, fake_linkedin: FakeLinkedIn
) -> None:
    state = begin_login(client)
    response = client.get(
        CALLBACK, params={"error": "user_cancelled_login", "state": state}, follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=user_cancelled_login"


def test_callback_rejects_a_missing_code(client: TestClient, fake_linkedin: FakeLinkedIn) -> None:
    state = begin_login(client)
    response = client.get(CALLBACK, params={"state": state}, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=missing_code"


def test_callback_refuses_to_reflect_an_unknown_error_code(
    client: TestClient, fake_linkedin: FakeLinkedIn
) -> None:
    state = begin_login(client)
    response = client.get(
        CALLBACK,
        params={"error": "<script>alert(1)</script>", "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=login_failed"


def test_successful_callback_clears_the_state_cookie(
    client: TestClient, fake_linkedin: FakeLinkedIn
) -> None:
    response = complete_login(client, fake_linkedin)
    assert response.status_code == 302
    assert 'lc_oauth_state=""' in response.headers["set-cookie"]


def test_rejected_token_exchange_does_not_create_a_user(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    fake_linkedin.token_status = 400
    response = complete_login(client, fake_linkedin)
    assert response.status_code == 302
    assert (
        response.headers["location"] == "http://localhost:5173/login?error=linkedin_code_rejected"
    )
    assert db.scalar(select(User)) is None


def test_linkedin_outage_is_reported_as_unavailable_not_a_user_error(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    fake_linkedin.token_status = 503
    response = complete_login(client, fake_linkedin)
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/login?error=linkedin_unavailable"
    assert db.scalar(select(User)) is None


def test_rejected_userinfo_does_not_create_a_user(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    fake_linkedin.userinfo_status = 401
    response = complete_login(client, fake_linkedin)
    assert response.status_code == 302
    assert (
        response.headers["location"] == "http://localhost:5173/login?error=linkedin_token_rejected"
    )
    assert db.scalar(select(User)) is None


def test_profile_without_email_is_accepted(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    fake_linkedin.email = None
    response = complete_login(client, fake_linkedin)
    assert response.status_code == 302

    user = db.scalar(select(User).where(User.linkedin_sub == fake_linkedin.sub))
    assert user is not None
    assert user.email is None
    assert user.email_verified is False


def test_repeat_login_reuses_the_same_user(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    complete_login(client, fake_linkedin)
    complete_login(client, fake_linkedin)

    assert len(db.scalars(select(User)).all()) == 1
    assert len(db.scalars(select(OAuthCredential)).all()) == 1
    assert len(db.scalars(select(AuthSession)).all()) == 2


def test_me_returns_the_signed_in_user(client: TestClient, fake_linkedin: FakeLinkedIn) -> None:
    complete_login(client, fake_linkedin)
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == fake_linkedin.email
    assert body["user"]["kind"] == "linkedin"
    assert body["linkedin_connected"] is True
    assert body["csrf_token"]
    # The deployment never funds inference, so it never reports a quota.
    assert "quota" not in body
    assert "access_token" not in response.text
    assert "AQV" not in response.text


def test_me_is_401_when_signed_out(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["title"] == "not_authenticated"


def test_logout_requires_a_csrf_token(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    complete_login(client, fake_linkedin)
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 403
    assert response.json()["title"] == "csrf_failed"
    assert len(db.scalars(select(AuthSession)).all()) == 1


def test_logout_revokes_the_session_row(
    client: TestClient, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    complete_login(client, fake_linkedin)
    token = client.get("/api/v1/auth/me").json()["csrf_token"]

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token})
    assert response.status_code == 204
    assert db.scalars(select(AuthSession)).all() == []

    assert client.get("/api/v1/auth/me").status_code == 401
