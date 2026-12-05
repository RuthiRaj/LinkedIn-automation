from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.config import Settings
from app.errors import AppError
from app.services.linkedin_oauth import (
    LinkedInProfile,
    LinkedInToken,
    build_authorize_url,
    exchange_code,
    fetch_userinfo,
    token_expiry,
)

REQUEST = httpx.Request("POST", "https://www.linkedin.com/oauth/v2/accessToken")


def raise_network(*_args: object, **_kwargs: object) -> None:
    raise httpx.ConnectError("no route to host", request=REQUEST)


def test_authorize_url_carries_the_expected_parameters(settings: Settings) -> None:
    url = build_authorize_url(settings, "state-value")
    assert url.startswith("https://www.linkedin.com/oauth/v2/authorization?")
    assert "response_type=code" in url
    assert "scope=openid+profile+email" in url
    assert "state=state-value" in url
    assert "code_challenge" not in url


def test_exchange_reports_an_unreachable_linkedin(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    monkeypatch.setattr(httpx, "post", raise_network)
    with pytest.raises(AppError) as raised:
        exchange_code(settings, "code")
    assert raised.value.code == "linkedin_unavailable"


def test_exchange_rejects_a_non_json_body(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    class Bad:
        status_code = 200

        def json(self) -> object:
            raise ValueError("not json")

    monkeypatch.setattr(httpx, "post", lambda *a, **k: Bad())
    with pytest.raises(AppError) as raised:
        exchange_code(settings, "code")
    assert raised.value.code == "linkedin_bad_response"


def test_userinfo_reports_an_unreachable_linkedin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(httpx, "get", raise_network)
    with pytest.raises(AppError) as raised:
        fetch_userinfo("token")
    assert raised.value.code == "linkedin_unavailable"


def test_userinfo_maps_a_server_error_to_bad_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Failure:
        status_code = 403

        def json(self) -> dict[str, str]:
            return {"message": "forbidden"}

    monkeypatch.setattr(httpx, "get", lambda *a, **k: Failure())
    with pytest.raises(AppError) as raised:
        fetch_userinfo("token")
    assert raised.value.code == "linkedin_bad_response"


def test_userinfo_requires_a_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoSubject:
        status_code = 200

        def json(self) -> dict[str, str]:
            return {"name": "No Subject"}

    monkeypatch.setattr(httpx, "get", lambda *a, **k: NoSubject())
    with pytest.raises(AppError) as raised:
        fetch_userinfo("token")
    assert raised.value.code == "linkedin_bad_response"


def test_locale_object_becomes_a_tag() -> None:
    profile = LinkedInProfile.model_validate(
        {"sub": "s", "locale": {"country": "GB", "language": "en"}}
    )
    assert profile.locale_tag == "en_GB"


def test_locale_string_is_passed_through() -> None:
    profile = LinkedInProfile.model_validate({"sub": "s", "locale": "de_DE"})
    assert profile.locale_tag == "de_DE"


def test_locale_is_optional() -> None:
    profile = LinkedInProfile.model_validate({"sub": "s"})
    assert profile.locale_tag is None
    assert profile.email is None
    assert profile.email_verified is False


def test_token_expiry_uses_expires_in() -> None:
    token = LinkedInToken(access_token="t", expires_in=3600)
    expiry = token_expiry(token)
    assert timedelta(minutes=59) < expiry - datetime.now(UTC) < timedelta(minutes=61)
