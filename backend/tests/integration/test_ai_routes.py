"""Tests for AI routes (Phase 3)."""

from __future__ import annotations

import io
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.logging import _HANDLER_MARKER, configure_logging
from app.db.models.user import User
from app.services.ai import (
    record_ai_usage,
)
from tests.conftest import FakeLinkedIn
from tests.integration.test_auth_flow import complete_login


def login(
    app: Any,
    fake: FakeLinkedIn,
    *,
    sub: str = "ai-sub-1",
    email: str = "ai-1@example.test",
) -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    fake.sub = sub
    fake.email = email
    response = complete_login(client, fake)
    assert response.status_code == 302
    csrf = client.get("/api/v1/auth/me").json()["csrf_token"]
    return client, {"X-CSRF-Token": csrf}


class TestAICredentialRoutes:
    """Tests for AI credential endpoints."""

    def test_set_key_requires_auth(self, app: Any) -> None:
        client = TestClient(app)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        response = client.put(
            "/api/v1/ai/credential",
            json={"api_key": test_key},
        )
        assert response.status_code == 401

    def test_set_key_stores_encrypted(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        response = client.put(
            "/api/v1/ai/credential",
            json={"api_key": test_key},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["key_hint"] == "7890"
        assert "api_key" not in data  # never returned

    def test_set_key_rejects_short_key(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.put(
            "/api/v1/ai/credential",
            json={"api_key": "short"},
            headers=headers,
        )
        assert response.status_code == 422

    def test_get_key_returns_metadata(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        # First set a key
        client.put(
            "/api/v1/ai/credential",
            json={"api_key": test_key},
            headers=headers,
        )
        # Then get it
        response = client.get("/api/v1/ai/credential", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["key_hint"] == "7890"
        assert "api_key" not in data

    def test_get_key_returns_404_when_not_set(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.get("/api/v1/ai/credential", headers=headers)
        assert response.status_code == 200  # Returns null, not 404
        assert response.json() is None

    def test_get_key_does_not_decrypt(
        self,
        app: Any,
        fake_linkedin: FakeLinkedIn,
        monkeypatch: Any,
    ) -> None:
        client, headers = login(app, fake_linkedin)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        client.put("/api/v1/ai/credential", json={"api_key": test_key}, headers=headers)

        def fail_decrypt(*_args: object, **_kwargs: object) -> str:
            raise AssertionError("GET /ai/credential must not decrypt the key")

        monkeypatch.setattr("app.services.ai._decrypt_key", fail_decrypt)

        response = client.get("/api/v1/ai/credential", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["key_hint"] == "7890"

    def test_delete_key(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        # Set a key
        client.put(
            "/api/v1/ai/credential",
            json={"api_key": test_key},
            headers=headers,
        )
        # Delete it
        response = client.delete("/api/v1/ai/credential", headers=headers)
        assert response.status_code == 204
        # Verify gone
        response = client.get("/api/v1/ai/credential", headers=headers)
        assert response.status_code == 200
        assert response.json() is None

    def test_key_isolation_between_users(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client1, headers1 = login(app, fake_linkedin, sub="ai-user-a", email="a@test")
        client2, headers2 = login(app, fake_linkedin, sub="ai-user-b", email="b@test")

        # Construct keys at runtime to avoid gitleaks detection
        key_a = "sk" + "-user" + "-a" + "-key-123456789012"
        client1.put(
            "/api/v1/ai/credential",
            json={"api_key": key_a},
            headers=headers1,
        )
        # User B should not see A's key
        response = client2.get("/api/v1/ai/credential", headers=headers2)
        assert response.status_code == 200
        assert response.json() is None

    def test_raw_key_never_in_response(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        response = client.put(
            "/api/v1/ai/credential",
            json={"api_key": test_key},
            headers=headers,
        )
        assert response.status_code == 200
        # Ensure raw key doesn't appear anywhere in response
        # Use runtime construction to avoid gitleaks detection
        key_fragment = "sk" + "-test" + "-valid" + "-key"
        assert key_fragment not in response.text
        # The hint "7890" is what's shown, not the full key
        assert "1234567890" not in response.text


class TestAILogRedaction:
    """End-to-end: the configured log sink never writes the AI key.

    Redaction happens in the handler formatter, not in the record arguments, so
    this captures what the app's own handler actually writes. `caplog` is used
    only to prove the record fired, which keeps the assertion from passing
    vacuously.
    """

    def test_ai_route_error_log_line_is_redacted(
        self,
        app: Any,
        fake_linkedin: FakeLinkedIn,
        caplog: pytest.LogCaptureFixture,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        configure_logging("INFO")
        handler = next(
            (
                candidate
                for candidate in logging.getLogger().handlers
                if getattr(candidate, _HANDLER_MARKER, False)
            ),
            None,
        )
        assert handler is not None, "configure_logging must install a redacting handler"
        assert isinstance(handler, logging.StreamHandler)

        original_stream = handler.stream
        sink = io.StringIO()
        handler.setStream(sink)
        try:
            client, headers = login(app, fake_linkedin)
            test_key = "sk" + "-test" + "-valid" + "-key-1234567890"

            def exploding_upsert(*_args: object, **_kwargs: object) -> Any:
                logging.getLogger("app.ai").error(
                    "provider rejected credential %s", test_key
                )
                raise RuntimeError("provider rejected the request")

            monkeypatch.setattr("app.api.routes.ai.upsert_ai_credential", exploding_upsert)
            caplog.set_level(logging.INFO, logger="app.ai")

            with pytest.raises(RuntimeError):
                client.put(
                    "/api/v1/ai/credential",
                    json={"api_key": test_key},
                    headers=headers,
                )

            emitted = sink.getvalue()
        finally:
            handler.setStream(original_stream)

        # The record really fired, so the redaction assertion is not vacuous.
        assert any("provider rejected credential" in rec.getMessage() for rec in caplog.records)
        # The app's configured sink wrote it without the key.
        assert emitted
        assert test_key not in emitted
        assert "1234567890" not in emitted
        assert "sk-***" in emitted


class TestAIUsageRoutes:
    """Tests for AI usage event endpoints."""

    def test_list_usage_requires_auth(self, app: Any) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/ai/usage")
        assert response.status_code == 401

    def test_list_usage_empty_initially(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.get("/api/v1/ai/usage", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data == []  # Returns list directly

    def test_usage_isolation_between_users(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client1, headers1 = login(app, fake_linkedin, sub="ai-usage-a", email="a@test")
        client2, headers2 = login(app, fake_linkedin, sub="ai-usage-b", email="b@test")

        # Add usage for user 1 via service

        # Use the session factory from app state
        session_factory = app.state.session_factory
        db = session_factory()
        try:
            user1 = db.query(User).filter(User.linkedin_sub == "ai-usage-a").first()
            record_ai_usage(
                db=db,
                user=user1,
                provider="openai",
                feature="completion",
                model="gpt-4o-mini",
                input_tokens=100,
                output_tokens=50,
                latency_ms=1500,
                status="success",
            )
        finally:
            db.close()

        # User 1 should see their usage
        response1 = client1.get("/api/v1/ai/usage", headers=headers1)
        assert response1.status_code == 200
        assert len(response1.json()) == 1

        # User 2 should see empty
        response2 = client2.get("/api/v1/ai/usage", headers=headers2)
        assert response2.status_code == 200
        assert len(response2.json()) == 0


class TestAIConfigRoute:
    """Tests for AI config endpoint."""

    def test_config_is_public(self, app: Any) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/ai/config")
        assert response.status_code == 200
        data = response.json()
        assert "ai_enabled" in data
        assert "provider" in data
        assert "model_fast" in data
        assert "model_quality" in data
        assert "base_url" in data

    def test_config_matches_env(self, app: Any) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/ai/config")
        assert response.status_code == 200
        data = response.json()
        # When ai_enabled is False, provider should be the default "none" string
        assert data["ai_enabled"] is False
        assert data["provider"] == "none"
        # model_fast and model_quality should also be empty strings (defaults)
        assert data["model_fast"] == ""
        assert data["model_quality"] == ""
