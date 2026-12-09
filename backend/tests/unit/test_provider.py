"""Provider client: request shape, error mapping, usage records, no key leaks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.models.ai import AIUsageEvent
from app.db.models.user import User
from app.errors import AppError
from app.services.provider import (
    Completion,
    OpenAICompatibleProvider,
    ProviderFailure,
    call_model,
)


@dataclass
class FakeResponse:
    status_code: int
    payload: dict[str, Any] | None

    def json(self) -> dict[str, Any]:
        if self.payload is None:
            raise ValueError("not json")
        return self.payload


class Recorder:
    def __init__(self, response: FakeResponse | None = None, exc: Exception | None = None) -> None:
        self.response = response
        self.exc = exc
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        if self.exc is not None:
            raise self.exc
        assert self.response is not None
        return self.response


def _provider() -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url="https://api.example.test/v1",
        api_key="sk-test-secret-key",
        timeout=10,
    )


def _ok_response(text: str = "A draft") -> FakeResponse:
    return FakeResponse(
        200,
        {
            "choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 7},
        },
    )


def _complete(provider: OpenAICompatibleProvider) -> Completion:
    return provider.complete(
        system="system",
        prompt="prompt",
        model="model-x",
        max_tokens=256,
        feature="job:cover_letter",
    )


class TestOpenAICompatibleProvider:
    def test_sends_expected_request(self, monkeypatch: pytest.MonkeyPatch) -> None:
        recorder = Recorder(_ok_response())
        monkeypatch.setattr(httpx, "post", recorder.post)

        result = _complete(_provider())

        assert result.text == "A draft"
        assert result.input_tokens == 12
        assert result.output_tokens == 7
        call = recorder.calls[0]
        assert call["url"] == "https://api.example.test/v1/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer sk-test-secret-key"
        assert call["json"]["model"] == "model-x"
        assert call["json"]["max_completion_tokens"] == 256
        assert call["json"]["messages"][0]["role"] == "system"
        assert call["json"]["messages"][1]["content"] == "prompt"
        # The key travels in a header only, never in the URL or body.
        assert "sk-test-secret-key" not in call["url"]
        assert "sk-test-secret-key" not in str(call["json"])

    @pytest.mark.parametrize(
        ("status", "code"),
        [
            (401, "ai_auth_failed"),
            (403, "ai_auth_failed"),
            (402, "ai_quota_exceeded"),
            (429, "ai_rate_limited"),
            (500, "ai_unavailable"),
            (503, "ai_unavailable"),
            (400, "ai_bad_response"),
        ],
    )
    def test_maps_status_codes(
        self, monkeypatch: pytest.MonkeyPatch, status: int, code: str
    ) -> None:
        monkeypatch.setattr(httpx, "post", Recorder(FakeResponse(status, {})).post)
        with pytest.raises(ProviderFailure) as caught:
            _complete(_provider())
        assert caught.value.code == code
        assert "sk-test-secret-key" not in str(caught.value)

    def test_timeout_is_mapped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        recorder = Recorder(exc=httpx.TimeoutException("timed out"))
        monkeypatch.setattr(httpx, "post", recorder.post)
        with pytest.raises(ProviderFailure) as caught:
            _complete(_provider())
        assert caught.value.code == "ai_timeout"

    def test_invalid_body_is_mapped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(httpx, "post", Recorder(FakeResponse(200, None)).post)
        with pytest.raises(ProviderFailure) as caught:
            _complete(_provider())
        assert caught.value.code == "ai_bad_response"


class TestCallModel:
    def test_missing_key_raises_generic_error(
        self, db: Session, user: User, box: SecretBox, settings: Settings
    ) -> None:
        settings.ai_provider = "openai"
        settings.ai_base_url = "https://api.example.test/v1"
        settings.model_quality = "model-x"
        with pytest.raises(AppError) as caught:
            call_model(
                db,
                user,
                box,
                settings,
                feature="job:cover_letter",
                system="s",
                prompt="p",
            )
        assert caught.value.code == "ai_key_missing"
        assert caught.value.status_code == 409

    def test_mock_call_records_usage(
        self, db: Session, user: User, box: SecretBox, settings: Settings
    ) -> None:
        settings.ai_provider = "mock"
        settings.model_quality = "mock-model"
        result = call_model(
            db,
            user,
            box,
            settings,
            feature="job:cover_letter",
            system="s",
            prompt="p",
        )
        assert result.text

        event = db.scalar(select(AIUsageEvent).where(AIUsageEvent.user_id == user.id))
        assert event is not None
        assert event.provider == "mock"
        assert event.feature == "job:cover_letter"
        assert event.status == "completed"
        assert event.input_tokens > 0

    def test_failure_records_code_not_provider_text(
        self, db: Session, user: User, box: SecretBox, settings: Settings
    ) -> None:
        settings.ai_provider = "mock"

        class FailingProvider:
            def complete(
                self,
                *,
                system: str,
                prompt: str,
                model: str,
                max_tokens: int,
                feature: str,
            ) -> Completion:
                raise ProviderFailure("ai_timeout", status_code=504)

        with pytest.raises(AppError) as caught:
            call_model(
                db,
                user,
                box,
                settings,
                feature="outreach_draft",
                system="s",
                prompt="p",
                provider_override=FailingProvider(),
            )
        assert caught.value.code == "ai_timeout"
        assert "sk-" not in str(caught.value)

        event = db.scalar(select(AIUsageEvent).where(AIUsageEvent.user_id == user.id))
        assert event is not None
        assert event.status == "failed"
        assert event.error_code == "ai_timeout"
