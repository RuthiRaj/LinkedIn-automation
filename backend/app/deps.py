"""Request-scoped dependencies.

Everything is read from `app.state`, so tests can build an app with its own
settings, engine and secret box without touching process globals.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session as DbSession

from app.config import Settings
from app.core.crypto import SecretBox
from app.core.csrf import CSRF_HEADER, verify_csrf
from app.core.sessions import resolve_session
from app.db.models.user import AuthSession, User
from app.errors import AppError
from app.services.provider import LLMProvider
from app.services.rate_limiter import RateLimitBucket, rate_limit_dependency


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_secret_box(request: Request) -> SecretBox:
    box: SecretBox = request.app.state.secret_box
    return box


def get_llm_provider(request: Request) -> LLMProvider | None:
    """Test seam: an app may install a scripted provider on its state."""
    provider: LLMProvider | None = getattr(request.app.state, "llm_provider", None)
    return provider


def get_db(request: Request) -> Iterator[DbSession]:
    factory = request.app.state.session_factory
    db: DbSession = factory()
    try:
        yield db
    finally:
        db.close()


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbDep = Annotated[DbSession, Depends(get_db)]
SecretBoxDep = Annotated[SecretBox, Depends(get_secret_box)]
LLMProviderDep = Annotated[LLMProvider | None, Depends(get_llm_provider)]


def get_optional_session(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> AuthSession | None:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        return None
    return resolve_session(db, token, settings)


def get_current_session(
    session: Annotated[AuthSession | None, Depends(get_optional_session)],
) -> AuthSession:
    if session is None:
        raise AppError(401, "not_authenticated", "Sign in to continue.")
    return session


def get_current_user(
    session: Annotated[AuthSession, Depends(get_current_session)],
) -> User:
    return session.user


SessionDep = Annotated[AuthSession, Depends(get_current_session)]
UserDep = Annotated[User, Depends(get_current_user)]


def require_csrf(
    request: Request,
    session: SessionDep,
) -> None:
    """Guard every state-changing route.

    Phase 2 adds a route-inventory test that fails if a non-GET route is missing
    this dependency.
    """
    if not verify_csrf(session, request.headers.get(CSRF_HEADER)):
        raise AppError(
            403,
            "csrf_failed",
            "Missing or invalid CSRF token. Refresh the page and try again.",
        )


CsrfProtected = Depends(require_csrf)


# Rate limit dependencies for Phase 3 buckets
RateLimitAuthStart = Depends(rate_limit_dependency(RateLimitBucket.AUTH_START))
RateLimitCsvImport = Depends(rate_limit_dependency(RateLimitBucket.CSV_IMPORT))
RateLimitAiGeneration = Depends(rate_limit_dependency(RateLimitBucket.AI_GENERATION_USER))
RateLimitAiGenerationHourly = Depends(
    rate_limit_dependency(RateLimitBucket.AI_GENERATION_USER_HOURLY)
)
RateLimitAiGenerationIp = Depends(rate_limit_dependency(RateLimitBucket.AI_GENERATION_IP))
