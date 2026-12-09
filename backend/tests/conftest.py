"""Shared fixtures.

Every test builds its own app, engine and settings: no module-level globals, no
shared database, no ordering dependence.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.base import Base
from app.db.models.user import User
from app.main import create_app
from app.services.provider import Completion, MockProvider, ProviderFailure


@dataclass
class FakeResponse:
    status_code: int
    payload: dict[str, Any]

    def json(self) -> dict[str, Any]:
        return self.payload


@dataclass
class FakeLinkedIn:
    """Stands in for the two official endpoints. No network, no real account."""

    sub: str = "fake-sub-1"
    email: str | None = "member@example.test"
    name: str = "Test Member"
    token_status: int = 200
    userinfo_status: int = 200
    calls: list[str] = field(default_factory=list)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(f"POST {url}")
        # Assert the real request shape, so a regression in grant_type,
        # redirect_uri or credentials cannot pass silently.
        data = kwargs.get("data", {})
        assert data.get("grant_type") == "authorization_code"
        assert data.get("code") == "fake-auth-code"
        assert data.get("client_id")
        assert data.get("client_secret")
        assert str(data.get("redirect_uri", "")).endswith("/api/v1/auth/linkedin/callback")
        if self.token_status != 200:
            return FakeResponse(self.token_status, {"error": "invalid_request"})
        return FakeResponse(
            200,
            {
                "access_token": "AQV-fake-access-token",
                "expires_in": 5184000,
                "scope": "openid profile email",
                "token_type": "Bearer",
            },
        )

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(f"GET {url}")
        assert kwargs.get("headers", {}).get("Authorization") == "Bearer AQV-fake-access-token"
        if self.userinfo_status != 200:
            return FakeResponse(self.userinfo_status, {"error": "unauthorized"})
        payload: dict[str, Any] = {
            "sub": self.sub,
            "name": self.name,
            "given_name": "Test",
            "family_name": "Member",
            "picture": "https://media.example.test/photo.jpg",
            "locale": {"country": "GB", "language": "en"},
        }
        if self.email is not None:
            payload["email"] = self.email
            payload["email_verified"] = True
        return FakeResponse(200, payload)


@pytest.fixture
def fake_linkedin(monkeypatch: pytest.MonkeyPatch) -> FakeLinkedIn:
    fake = FakeLinkedIn()
    # The service module and this fixture share the same httpx module object.
    monkeypatch.setattr(httpx, "post", fake.post)
    monkeypatch.setattr(httpx, "get", fake.get)
    return fake


@pytest.fixture
def settings() -> Settings:
    # Set TEST_DATABASE_URL to run the same suite against Postgres in CI.
    return Settings(
        _env_file=None,
        environment="test",
        encryption_key=Fernet.generate_key().decode(),
        database_url=os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:"),
        linkedin_client_id="test-client-id",
        linkedin_client_secret="test-client-secret",
        linkedin_redirect_uri="http://localhost:8000/api/v1/auth/linkedin/callback",
        app_base_url="http://localhost:5173",
        allowed_origins="http://localhost:5173",
    )


@pytest.fixture
def app(settings: Settings) -> Iterator[Any]:
    application = create_app(settings)
    engine = application.state.engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield application
    engine.dispose()


@dataclass
class ScriptedProvider:
    """A provider whose answers and failures a test controls.

    It records the exact system/prompt pair so injection tests can assert what
    the model was actually shown.
    """

    responses: list[str] = field(default_factory=list)
    failure: ProviderFailure | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)

    def complete(
        self,
        *,
        system: str,
        prompt: str,
        model: str,
        max_tokens: int,
        feature: str,
    ) -> Completion:
        self.calls.append({"system": system, "prompt": prompt, "model": model, "feature": feature})
        if self.failure is not None:
            raise self.failure
        if self.responses:
            text = self.responses.pop(0)
        else:
            text = (
                MockProvider()
                .complete(
                    system=system,
                    prompt=prompt,
                    model=model,
                    max_tokens=max_tokens,
                    feature=feature,
                )
                .text
            )
        return Completion(
            text=text,
            model=model,
            input_tokens=len(prompt) // 4,
            output_tokens=len(text) // 4,
        )


@pytest.fixture
def scripted_provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
def ai_app(settings: Settings, scripted_provider: ScriptedProvider) -> Iterator[Any]:
    """An app with AI enabled and a scripted provider installed."""
    settings.ai_provider = "mock"
    settings.ai_base_url = "http://127.0.0.1:9/v1"
    settings.model_fast = "mock-fast"
    settings.model_quality = "mock-quality"
    application = create_app(settings)
    engine = application.state.engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    application.state.llm_provider = scripted_provider
    yield application
    engine.dispose()


@pytest.fixture
def ai_client(ai_app: Any) -> Iterator[TestClient]:
    with TestClient(ai_app, base_url="http://testserver") as test_client:
        yield test_client


@pytest.fixture
def client(app: Any) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://testserver") as test_client:
        yield test_client


@pytest.fixture
def session_factory(app: Any) -> sessionmaker[Session]:
    factory: sessionmaker[Session] = app.state.session_factory
    return factory


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def box(settings: Settings) -> SecretBox:
    return SecretBox(settings.fernet_keys)


@pytest.fixture
def user(db: Session) -> User:
    created = User(
        kind="linkedin",
        linkedin_sub="test-sub-1",
        email="member@example.test",
        name="Test Member",
        email_verified=True,
    )
    db.add(created)
    db.commit()
    db.refresh(created)
    return created
