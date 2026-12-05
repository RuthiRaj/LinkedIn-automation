"""Official LinkedIn endpoints only.

Nothing here scrapes, automates a browser, or calls a private API. If LinkedIn
is unreachable or rejects the code, the user sees a plain error and can retry.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings
from app.errors import AppError

AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"  # noqa: S105 - a URL, not a secret
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"

#: LinkedIn's documented default; treated as a fallback only.
DEFAULT_TOKEN_LIFETIME = 5_184_000  # 60 days
HTTP_TIMEOUT = 10.0


class LinkedInToken(BaseModel):
    access_token: str
    expires_in: int = DEFAULT_TOKEN_LIFETIME
    scope: str = ""
    token_type: str = "Bearer"  # noqa: S105 - an OAuth field name, not a secret


class LinkedInLocale(BaseModel):
    country: str | None = None
    language: str | None = None

    def as_tag(self) -> str | None:
        if self.language and self.country:
            return f"{self.language}_{self.country}"
        return self.language or self.country


class LinkedInProfile(BaseModel):
    sub: str = Field(min_length=1)
    name: str | None = None
    given_name: str | None = None
    family_name: str | None = None
    picture: str | None = None
    #: Optional per LinkedIn's docs; never assume presence.
    email: str | None = None
    email_verified: bool = False
    #: LinkedIn returns an object, e.g. {"country": "GB", "language": "en"}.
    locale: LinkedInLocale | str | None = None

    @property
    def locale_tag(self) -> str | None:
        if isinstance(self.locale, LinkedInLocale):
            return self.locale.as_tag()
        return self.locale


def build_authorize_url(settings: Settings, state: str) -> str:
    params = {
        "response_type": "code",
        "client_id": settings.linkedin_client_id,
        "redirect_uri": settings.linkedin_redirect_uri,
        "state": state,
        "scope": " ".join(settings.scope_list),
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(settings: Settings, code: str) -> LinkedInToken:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": settings.linkedin_client_id,
        "client_secret": settings.linkedin_client_secret,
        "redirect_uri": settings.linkedin_redirect_uri,
    }
    try:
        response = httpx.post(
            TOKEN_URL,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=HTTP_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise AppError(
            502, "linkedin_unavailable", "Could not reach LinkedIn. Please try again."
        ) from exc

    if response.status_code >= 500:
        # LinkedIn is down, not the user's fault: do not blame the code.
        raise AppError(
            502, "linkedin_unavailable", "LinkedIn is temporarily unavailable. Try again."
        )
    if response.status_code >= 400:
        # The body may contain the code; do not echo it to the client or logs.
        raise AppError(
            400,
            "linkedin_code_rejected",
            "LinkedIn rejected the sign-in attempt. Please start again.",
        )
    try:
        return LinkedInToken.model_validate(response.json())
    except (ValidationError, ValueError) as exc:
        raise AppError(
            502, "linkedin_bad_response", "LinkedIn returned an unexpected response."
        ) from exc


def fetch_userinfo(access_token: str) -> LinkedInProfile:
    try:
        response = httpx.get(
            USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise AppError(
            502, "linkedin_unavailable", "Could not reach LinkedIn. Please try again."
        ) from exc

    if response.status_code == 401:
        raise AppError(401, "linkedin_token_rejected", "LinkedIn rejected the access token.")
    if response.status_code >= 400:
        raise AppError(502, "linkedin_bad_response", "LinkedIn returned an error.")
    try:
        return LinkedInProfile.model_validate(response.json())
    except (ValidationError, ValueError) as exc:
        raise AppError(
            502, "linkedin_bad_response", "LinkedIn returned an unexpected profile."
        ) from exc


def token_expiry(token: LinkedInToken) -> datetime:
    return datetime.now(UTC) + timedelta(seconds=token.expires_in)
