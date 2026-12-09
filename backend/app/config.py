"""Application settings.

Fail fast: a misconfigured deployment must refuse to start rather than run with
an ephemeral key or an insecure cookie. Every secret arrives from the environment.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "staging", "prod"]

GENERATE_KEY_HINT = (
    "Generate one with: uv run python -c "
    '"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Environment = "dev"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    allowed_origins: str = "http://localhost:5173"

    database_url: str = "sqlite+pysqlite:///./dev.db"
    session_ttl_days: int = 30
    session_absolute_ttl_days: int = 90

    #: Fernet key(s). The first key encrypts; older keys are decrypt-only so a
    #: rotation does not invalidate stored LinkedIn tokens.
    encryption_key: str = ""
    encryption_key_old: str = ""

    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    linkedin_redirect_uri: str = "http://localhost:8000/api/v1/auth/linkedin/callback"
    linkedin_scopes: str = "openid profile email"
    linkedin_api_version: str = "202611"

    #: AI is bring-your-own-key and provider-agnostic. There is deliberately no
    #: operator-level API key: the deployment can never pay for inference.
    #: `none` disables AI features and leaves the rest of the app working.
    ai_provider: str = "none"
    ai_base_url: str = ""
    model_fast: str = ""
    model_quality: str = ""
    #: Hard ceiling on one provider call. A free-tier instance must not hang on
    #: a stalled upstream. Both values are server-side only (no SSRF surface).
    ai_timeout_seconds: float = 30.0
    ai_max_output_tokens: int = 1200
    #: Demo tenants arrive in Phase 5. Advertising the flag earlier would make
    #: /config claim a feature that does not exist.
    demo_enabled: bool = False
    publish_enabled: bool = False

    #: Global request cap. It must sit above `max_import_bytes` so multipart
    #: framing does not reject a file that is itself within the import limit.
    max_request_bytes: int = 4_194_304
    #: Connections.csv is the only upload. 2 MB / 5 000 rows is generous for a
    #: personal export and keeps parsing bounded on a free-tier instance.
    max_import_bytes: int = 2_097_152
    max_import_rows: int = 5_000

    #: Serve the built SPA from this API process. Same-origin by construction,
    #: which is the only setup where `SameSite=Lax` cookies work without a proxy.
    serve_spa: bool = False
    frontend_dist: str = "frontend_dist"

    @field_validator("encryption_key", "encryption_key_old")
    @classmethod
    def _valid_fernet_key(cls, value: str) -> str:
        if value:
            Fernet(value.encode())  # raises on a malformed key
        return value

    @property
    def is_production(self) -> bool:
        return self.environment in {"staging", "prod"}

    @property
    def secure_cookies(self) -> bool:
        return self.is_production

    @property
    def cookie_name(self) -> str:
        # __Host- requires Secure + Path=/ + no Domain, so it is production-only.
        return "__Host-lc_session" if self.secure_cookies else "lc_session"

    @property
    def state_cookie_name(self) -> str:
        # __Host- also prevents a sibling subdomain from tossing its own cookie,
        # which is what turns OAuth state into login CSRF.
        return "__Host-lc_oauth_state" if self.secure_cookies else "lc_oauth_state"

    @property
    def state_cookie_path(self) -> str:
        # __Host- requires Path=/ exactly; dev can stay narrow.
        return "/" if self.secure_cookies else "/api/v1/auth"

    def derive_key(self, purpose: str) -> bytes:
        """Purpose-specific subkey from the master key.

        The Fernet key must not double as an HMAC key for cookies and IP
        hashes; HKDF keeps the domains separate without adding settings.
        """
        return HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=purpose.encode("ascii"),
        ).derive(self.encryption_key.encode("ascii"))

    @property
    def ai_enabled(self) -> bool:
        return self.ai_provider.strip().lower() not in {"", "none"}

    @property
    def origin_list(self) -> list[str]:
        # Browsers never send a trailing slash in `Origin`, so a configured
        # `https://app.example/` would silently fail every CORS check.
        return [
            origin.strip().rstrip("/")
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def scope_list(self) -> list[str]:
        return self.linkedin_scopes.split()

    @property
    def fernet_keys(self) -> list[str]:
        keys = [self.encryption_key]
        if self.encryption_key_old:
            keys.append(self.encryption_key_old)
        return keys

    @model_validator(mode="after")
    def _guards(self) -> Settings:
        if not self.encryption_key:
            raise ValueError(f"ENCRYPTION_KEY is required. {GENERATE_KEY_HINT}")
        if self.session_absolute_ttl_days < self.session_ttl_days:
            raise ValueError("SESSION_ABSOLUTE_TTL_DAYS must be >= SESSION_TTL_DAYS")
        if self.ai_timeout_seconds <= 0 or self.ai_timeout_seconds > 120:
            raise ValueError("AI_TIMEOUT_SECONDS must be between 0 and 120")
        if self.ai_max_output_tokens <= 0 or self.ai_max_output_tokens > 8_000:
            raise ValueError("AI_MAX_OUTPUT_TOKENS must be between 1 and 8000")
        if self.ai_enabled and self.ai_base_url:
            parsed = urlparse(self.ai_base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("AI_BASE_URL must be an absolute http(s) URL")
        if self.is_production:
            for name, url in (
                ("APP_BASE_URL", self.app_base_url),
                ("API_BASE_URL", self.api_base_url),
                ("LINKEDIN_REDIRECT_URI", self.linkedin_redirect_uri),
            ):
                if urlparse(url).scheme != "https":
                    raise ValueError(f"{name} must use https outside dev")
            if "*" in self.origin_list:
                raise ValueError("ALLOWED_ORIGINS must not contain '*' in production")
            if not self.linkedin_client_id or not self.linkedin_client_secret:
                raise ValueError("LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET are required")
        return self


@lru_cache
def get_settings() -> Settings:
    """Process-level settings for CLI entry points (alembic, scripts)."""
    return Settings()
