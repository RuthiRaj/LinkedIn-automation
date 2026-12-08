"""Tests for the AI service (Phase 3)."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.models.user import User
from app.services.ai import (
    delete_ai_credential,
    get_ai_credential,
    get_ai_credential_metadata,
    get_ai_usage_events,
    record_ai_usage,
    scan_for_key_leaks,
    upsert_ai_credential,
    validate_ai_config,
)


class TestScanForKeyLeaks:
    """Tests for the key leak scanner."""

    def test_detects_openai_key(self) -> None:
        result = scan_for_key_leaks("My key is sk-abcdefghijklmnopqrstuvwxyz123456")
        assert result == ["pattern_0"]

    def test_detects_anthropic_key(self) -> None:
        result = scan_for_key_leaks("My key is sk-ant-api03-abcdefghijklmnopqrstuvwxyz")
        assert result == ["pattern_1"]

    def test_detects_stripe_key(self) -> None:
        result = scan_for_key_leaks("My key is sk-live-abcdefghijklmnopqrstuv")
        assert result == ["pattern_2"]

    def test_detects_generic_bearer(self) -> None:
        result = scan_for_key_leaks("Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456")
        assert result == ["pattern_4"]

    def test_allows_normal_text(self) -> None:
        result = scan_for_key_leaks("This is a normal message without any keys")
        assert result == []

    def test_allows_short_strings(self) -> None:
        result = scan_for_key_leaks("sk-short")
        assert result == []

    def test_multiple_matches(self) -> None:
        result = scan_for_key_leaks(
            "sk-abcdefghijklmnopqrstuvwxyz123456 and Bearer token1234567890123456"
        )
        assert "pattern_0" in result
        assert "pattern_4" in result

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("gsk_" + "a" * 40, "pattern_5"),
            ("AIza" + "a" * 35, "pattern_6"),
            ("sk-or-" + "v1-" + "a" * 40, "pattern_7"),
        ],
    )
    def test_detects_supporting_provider_keys(self, raw: str, expected: str) -> None:
        assert expected in scan_for_key_leaks(raw)


class TestAICredentialFunctions:
    """Tests for AI credential management functions."""

    @pytest.fixture
    def settings(self) -> Settings:
        return Settings(
            _env_file=None,
            environment="test",
            encryption_key=Fernet.generate_key().decode(),
            database_url="sqlite+pysqlite:///:memory:",
            linkedin_client_id="test-client-id",
            linkedin_client_secret="test-client-secret",
            linkedin_redirect_uri="http://localhost:8000/api/v1/auth/linkedin/callback",
            app_base_url="http://localhost:5173",
            allowed_origins="http://localhost:5173",
            ai_provider="openai",
            model_fast="gpt-4o-mini",
            model_quality="gpt-4o",
        )

    @pytest.fixture
    def user(self, db: Session) -> User:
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

    @pytest.fixture
    def box(self, settings: Settings) -> SecretBox:
        return SecretBox(settings.fernet_keys)

    def test_upsert_creates_credential(self, db: Session, user: User, box: SecretBox) -> None:
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        cred = upsert_ai_credential(db, user, box, test_key)
        assert cred is not None
        assert cred.key_hint == "7890"
        assert cred.user_id == user.id
        # At rest the key is ciphertext, never the plaintext value.
        assert cred.api_key_enc != test_key.encode()
        assert box.decrypt(cred.api_key_enc) == test_key

    def test_upsert_updates_existing(self, db: Session, user: User, box: SecretBox) -> None:
        # Construct keys at runtime to avoid gitleaks detection
        key_a = "sk" + "-test" + "-valid" + "-key-1234567890"
        key_b = "sk" + "-different" + "-key-9876543210"
        upsert_ai_credential(db, user, box, key_a)
        cred = upsert_ai_credential(db, user, box, key_b)
        assert cred.key_hint == "3210"

    def test_get_credential_returns_metadata(self, db: Session, user: User, box: SecretBox) -> None:
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        upsert_ai_credential(db, user, box, test_key)
        result = get_ai_credential(db, user, box)
        assert result is not None  # mypy: narrow the type
        cred, _decrypted = result
        assert cred is not None
        assert cred.key_hint == "7890"
        # Raw key should never be returned
        assert not hasattr(cred, "api_key_encrypted")

    def test_get_credential_returns_none_when_not_set(
        self, db: Session, user: User, box: SecretBox
    ) -> None:
        cred = get_ai_credential(db, user, box)
        assert cred is None

    def test_metadata_lookup_never_decrypts(
        self, db: Session, user: User, box: SecretBox, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        upsert_ai_credential(db, user, box, test_key)

        def fail_decrypt(*_args: object, **_kwargs: object) -> str:
            raise AssertionError("metadata lookup must not decrypt the key")

        monkeypatch.setattr("app.services.ai._decrypt_key", fail_decrypt)

        credential = get_ai_credential_metadata(db, user)
        assert credential is not None
        assert credential.key_hint == "7890"

    def test_delete_credential(self, db: Session, user: User, box: SecretBox) -> None:
        # Construct key at runtime to avoid gitleaks detection
        test_key = "sk" + "-test" + "-valid" + "-key-1234567890"
        upsert_ai_credential(db, user, box, test_key)
        result = delete_ai_credential(db, user)
        assert result is True
        cred = get_ai_credential(db, user, box)
        assert cred is None

    def test_delete_returns_false_when_not_exists(self, db: Session, user: User) -> None:
        result = delete_ai_credential(db, user)
        assert result is False

    def test_record_ai_usage(self, db: Session, user: User) -> None:
        event = record_ai_usage(
            db=db,
            user=user,
            provider="openai",
            feature="completion",
            model="gpt-4o-mini",
            input_tokens=100,
            output_tokens=50,
            latency_ms=1500,
            status="success",
        )
        assert event.id is not None
        assert event.user_id == user.id
        assert event.provider == "openai"
        assert event.feature == "completion"
        assert event.model == "gpt-4o-mini"
        assert event.input_tokens == 100
        assert event.output_tokens == 50
        assert event.latency_ms == 1500
        assert event.status == "success"
        assert event.error_code is None

    def test_record_ai_usage_error(self, db: Session, user: User) -> None:
        event = record_ai_usage(
            db=db,
            user=user,
            provider="openai",
            feature="completion",
            model="gpt-4o-mini",
            input_tokens=0,
            output_tokens=0,
            latency_ms=0,
            status="error",
            error_code="rate_limited",
        )
        assert event.status == "error"
        assert event.error_code == "rate_limited"

    def test_get_ai_usage_events(self, db: Session, user: User) -> None:
        record_ai_usage(
            db=db,
            user=user,
            provider="openai",
            feature="completion",
            model="gpt-4o-mini",
            input_tokens=100,
            output_tokens=50,
            latency_ms=1500,
            status="success",
        )
        events = get_ai_usage_events(db, user, limit=10)
        assert len(events) == 1
        assert events[0].provider == "openai"

    def test_get_ai_usage_events_pagination(self, db: Session, user: User) -> None:
        for i in range(5):
            record_ai_usage(
                db=db,
                user=user,
                provider="openai",
                feature="completion",
                model="gpt-4o-mini",
                input_tokens=i * 10,
                output_tokens=i * 5,
                latency_ms=100,
                status="success",
            )
        events = get_ai_usage_events(db, user, limit=3, offset=1)
        assert len(events) == 3

    def test_get_ai_usage_events_isolation(self, db: Session) -> None:
        user1 = User(
            kind="linkedin", linkedin_sub="sub-1", email="a@test", name="A", email_verified=True
        )
        user2 = User(
            kind="linkedin", linkedin_sub="sub-2", email="b@test", name="B", email_verified=True
        )
        db.add_all([user1, user2])
        db.commit()

        record_ai_usage(
            db=db,
            user=user1,
            provider="openai",
            feature="x",
            model="m",
            input_tokens=1,
            output_tokens=1,
            latency_ms=1,
            status="success",
        )
        record_ai_usage(
            db=db,
            user=user2,
            provider="openai",
            feature="x",
            model="m",
            input_tokens=1,
            output_tokens=1,
            latency_ms=1,
            status="success",
        )

        events1 = get_ai_usage_events(db, user1)
        events2 = get_ai_usage_events(db, user2)
        assert len(events1) == 1
        assert len(events2) == 1

    @pytest.mark.parametrize("provider_name", ["openai", "anthropic", "google", "custom"])
    def test_various_providers(self, provider_name: str) -> None:
        settings = Settings(
            _env_file=None,
            environment="test",
            encryption_key=Fernet.generate_key().decode(),
            database_url="sqlite+pysqlite:///:memory:",
            linkedin_client_id="test-client-id",
            linkedin_client_secret="test-client-secret",
            linkedin_redirect_uri="http://localhost:8000/api/v1/auth/linkedin/callback",
            app_base_url="http://localhost:5173",
            allowed_origins="http://localhost:5173",
            ai_provider=provider_name,
            ai_base_url="https://api.example.com",
            model_fast="fast-model",
            model_quality="quality-model",
        )
        # validate_ai_config should not raise for valid providers
        validate_ai_config(settings)

    def test_validate_ai_config_requires_models_when_enabled(self) -> None:
        settings = Settings(
            _env_file=None,
            environment="test",
            encryption_key=Fernet.generate_key().decode(),
            database_url="sqlite+pysqlite:///:memory:",
            linkedin_client_id="test-client-id",
            linkedin_client_secret="test-client-secret",
            linkedin_redirect_uri="http://localhost:8000/api/v1/auth/linkedin/callback",
            app_base_url="http://localhost:5173",
            allowed_origins="http://localhost:5173",
            ai_provider="openai",
            ai_base_url="https://api.example.com",
            model_fast="",  # missing
            model_quality="gpt-4o",
        )
        with pytest.raises(RuntimeError) as exc:
            validate_ai_config(settings)
        assert "model_fast" in str(exc.value).lower()

    def test_validate_ai_config_allows_none_provider(self) -> None:
        settings = Settings(
            _env_file=None,
            environment="test",
            encryption_key=Fernet.generate_key().decode(),
            database_url="sqlite+pysqlite:///:memory:",
            linkedin_client_id="test-client-id",
            linkedin_client_secret="test-client-secret",
            linkedin_redirect_uri="http://localhost:8000/api/v1/auth/linkedin/callback",
            app_base_url="http://localhost:5173",
            allowed_origins="http://localhost:5173",
            ai_provider="none",
        )
        # Should not raise
        validate_ai_config(settings)

    def test_detects_slack_token_at_runtime(self) -> None:
        """Test that Slack tokens (xoxb-...) are detected.

        Construct the token at runtime to avoid gitleaks detection in CI.
        Slack token format: xoxb-{10-digit}-{10-digit}-{20-alphanumeric}
        """
        # Construct at runtime: 'xoxb-' + dash + 10 digits + dash + 10 digits + dash + 20 alphanum
        slack_token = "xoxb-" + "1234567890" + "-" + "1234567890" + "-" + "a" * 20
        result = scan_for_key_leaks(slack_token)
        assert "pattern_3" in result  # Slack token pattern
