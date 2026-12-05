from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.config import Settings

KEY = Fernet.generate_key().decode()


def make(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "encryption_key": KEY,
        "database_url": "sqlite+pysqlite:///:memory:",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_missing_encryption_key_fails_fast() -> None:
    with pytest.raises(ValueError, match="ENCRYPTION_KEY is required"):
        make(encryption_key="")


def test_malformed_encryption_key_is_rejected() -> None:
    with pytest.raises(ValueError):
        make(encryption_key="not-a-fernet-key")


def test_production_rejects_plain_http() -> None:
    with pytest.raises(ValueError, match="APP_BASE_URL must use https"):
        make(environment="prod", app_base_url="http://app.example.com")


def test_production_rejects_wildcard_origin() -> None:
    with pytest.raises(ValueError, match="ALLOWED_ORIGINS"):
        make(
            environment="prod",
            app_base_url="https://app.example.com",
            api_base_url="https://api.example.com",
            linkedin_redirect_uri="https://api.example.com/api/v1/auth/linkedin/callback",
            allowed_origins="https://app.example.com,*",
        )


def test_production_requires_linkedin_credentials() -> None:
    with pytest.raises(ValueError, match="LINKEDIN_CLIENT_ID"):
        make(
            environment="prod",
            app_base_url="https://app.example.com",
            api_base_url="https://api.example.com",
            linkedin_redirect_uri="https://api.example.com/api/v1/auth/linkedin/callback",
            allowed_origins="https://app.example.com",
        )


def test_production_settings_are_accepted_when_complete() -> None:
    settings = make(
        environment="prod",
        app_base_url="https://app.example.com",
        api_base_url="https://api.example.com",
        linkedin_redirect_uri="https://api.example.com/api/v1/auth/linkedin/callback",
        allowed_origins="https://app.example.com",
        linkedin_client_id="id",
        linkedin_client_secret="secret",
    )
    assert settings.secure_cookies is True
    assert settings.cookie_name == "__Host-lc_session"


def test_dev_cookie_is_not_host_prefixed() -> None:
    settings = make()
    assert settings.secure_cookies is False
    assert settings.cookie_name == "lc_session"


def test_production_state_cookie_is_host_prefixed_and_root_scoped() -> None:
    settings = make(
        environment="prod",
        app_base_url="https://app.example.com",
        api_base_url="https://api.example.com",
        linkedin_redirect_uri="https://api.example.com/api/v1/auth/linkedin/callback",
        allowed_origins="https://app.example.com",
        linkedin_client_id="id",
        linkedin_client_secret="secret",
    )
    # __Host- makes the OAuth state cookie non-injectable from a sibling
    # subdomain, which is what would turn a tossed cookie into login CSRF.
    assert settings.state_cookie_name == "__Host-lc_oauth_state"
    assert settings.state_cookie_path == "/"


def test_dev_state_cookie_stays_narrow() -> None:
    settings = make()
    assert settings.state_cookie_name == "lc_oauth_state"
    assert settings.state_cookie_path == "/api/v1/auth"


def test_derived_keys_are_distinct_from_the_fernet_key() -> None:
    settings = make()
    master = settings.encryption_key.encode()
    state = settings.derive_key("oauth-state")
    ip = settings.derive_key("ip-hash")
    assert state != master
    assert ip != master
    assert state != ip


def test_origins_with_a_trailing_slash_are_normalised() -> None:
    settings = make(allowed_origins="https://app.example/, https://other.example")
    # Browsers never send a trailing slash in Origin.
    assert settings.origin_list == ["https://app.example", "https://other.example"]


def test_scope_and_origin_lists_are_parsed() -> None:
    settings = make(
        linkedin_scopes="openid profile email w_member_social",
        allowed_origins="https://a.example, https://b.example",
    )
    assert settings.scope_list == ["openid", "profile", "email", "w_member_social"]
    assert settings.origin_list == ["https://a.example", "https://b.example"]


@pytest.mark.parametrize("provider", ["none", "", "  NONE  "])
def test_ai_is_off_by_default_and_can_be_switched_off_explicitly(provider: str) -> None:
    assert make(ai_provider=provider).ai_enabled is False


@pytest.mark.parametrize("provider", ["groq", "gemini", "openrouter", "anthropic"])
def test_any_configured_provider_enables_ai(provider: str) -> None:
    assert make(ai_provider=provider).ai_enabled is True


def test_there_is_no_operator_ai_key_setting() -> None:
    """The deployment must never be able to pay for inference.

    Keys are per-user and stored encrypted; if an operator-level key field is
    ever added, this test fails on purpose.
    """
    assert not any("api_key" in field for field in Settings.model_fields)
