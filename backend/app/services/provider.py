"""Provider-agnostic model client.

The deployment never funds inference: the member's own key is decrypted at the
moment of the outbound call, inside `call_model`, and nowhere else. The key is
never placed in an exception, a log line, a URL, or `ai_usage_events`; failures
carry a stable code only.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import httpx

from app.config import Settings
from app.core.crypto import SecretBox
from app.errors import AppError
from app.services.ai import get_ai_credential, record_ai_usage

if TYPE_CHECKING:
    from sqlalchemy.orm import Session as DbSession

    from app.db.models.user import User

DEFAULT_MAX_OUTPUT_TOKENS = 1200

#: A provider failure becomes this user-facing message. The raw upstream body
#: is never surfaced because it can echo the key or account details.
ERROR_MESSAGES = {
    "ai_disabled": "AI drafting is not enabled on this deployment.",
    "ai_key_missing": "Add your AI provider key in Settings to use AI drafting.",
    "ai_timeout": "The AI provider took too long to respond. Try again in a moment.",
    "ai_rate_limited": "The AI provider is rate-limiting requests. Wait a little and try again.",
    "ai_quota_exceeded": (
        "Your AI provider rejected this request for quota or billing reasons. "
        "Check your provider account."
    ),
    "ai_auth_failed": "Your AI provider rejected the stored key. Re-enter it in Settings.",
    "ai_unavailable": "The AI provider is unavailable right now. Try again shortly.",
    "ai_bad_response": "The AI provider returned a response we could not use. Try again.",
}


@dataclass(frozen=True)
class Completion:
    """One successful model response, already parsed as data."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int


class ProviderFailure(Exception):
    """A provider-side failure with a stable, non-sensitive code."""

    def __init__(self, code: str, *, status_code: int) -> None:
        # The message is the code only; upstream text must never reach here.
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class LLMProvider(Protocol):
    def complete(
        self,
        *,
        system: str,
        prompt: str,
        model: str,
        max_tokens: int,
        feature: str,
    ) -> Completion: ...


class OpenAICompatibleProvider:
    """Chat Completions client for an OpenAI-compatible endpoint.

    Verified against the current Chat Completions reference: `POST
    {base_url}/chat/completions`, `Authorization: Bearer <key>`, a `messages`
    array, `max_completion_tokens`, and usage as `prompt_tokens` /
    `completion_tokens`.
    """

    def __init__(self, *, base_url: str, api_key: str, timeout: float) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._timeout = timeout

    def complete(
        self,
        *,
        system: str,
        prompt: str,
        model: str,
        max_tokens: int,
        feature: str,
    ) -> Completion:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_completion_tokens": max_tokens,
            "temperature": 0.4,
        }
        try:
            response = httpx.post(
                self._url,
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
            )
        except httpx.TimeoutException:
            raise ProviderFailure("ai_timeout", status_code=504) from None
        except httpx.HTTPError:
            raise ProviderFailure("ai_unavailable", status_code=502) from None

        if response.status_code in {401, 403}:
            raise ProviderFailure("ai_auth_failed", status_code=502)
        if response.status_code == 402:
            raise ProviderFailure("ai_quota_exceeded", status_code=402)
        if response.status_code == 429:
            raise ProviderFailure("ai_rate_limited", status_code=429)
        if response.status_code >= 500:
            raise ProviderFailure("ai_unavailable", status_code=502)
        if response.status_code >= 400:
            raise ProviderFailure("ai_bad_response", status_code=502)

        try:
            body = response.json()
            text = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
            input_tokens = int(usage.get("prompt_tokens", 0))
            output_tokens = int(usage.get("completion_tokens", 0))
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderFailure("ai_bad_response", status_code=502) from None

        if not isinstance(text, str) or not text.strip():
            raise ProviderFailure("ai_bad_response", status_code=502)
        return Completion(
            text=text.strip(),
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


class MockProvider:
    """Deterministic provider for tests and local demos. Makes no network call.

    `ScriptedProvider` in tests can queue arbitrary text to prove the validator
    blocks invented claims; this default only ever returns safe copy.
    """

    def complete(
        self,
        *,
        system: str,
        prompt: str,
        model: str,
        max_tokens: int,
        feature: str,
    ) -> Completion:
        if feature == "outreach_draft":
            text = (
                '{"notes": ['
                '{"angle": "shared_context", "text": "Hi, we both spend time on '
                'product work and I would value staying in touch."},'
                '{"angle": "specific_compliment", "text": "Your recent post was '
                'clear and generous with detail. I wanted to say so directly."},'
                '{"angle": "direct_ask", "text": "If you have ten minutes in the '
                'next week, I would like to ask one question about your team."}'
                '], "follow_ups": ['
                '{"step": 1, "text": "Thanks for connecting. No ask yet, just '
                'glad to be in touch."},'
                '{"step": 2, "text": "Share one specific thought about their '
                'work and ask a light question."},'
                '{"step": 3, "text": "If there is no reply, close the loop '
                'politely and leave the door open."}'
                "]}"
            )
        elif feature == "job:resume_bullets":
            text = (
                "- Delivered the responsibilities described in the role using the "
                "member's stated background.\n"
                "- Worked closely with cross-functional partners to ship reliable "
                "outcomes.\n"
                "- Communicated trade-offs clearly in writing and in review."
            )
        elif feature == "job:interview_prep":
            text = (
                "## Interview preparation\n\n"
                "### Company research\n"
                "- Read the company's recent announcements and product pages.\n\n"
                "### Questions to prepare\n"
                "- Walk through a project end to end and the decisions you made.\n"
                "- Describe a disagreement and how you resolved it.\n"
            )
        else:
            text = (
                "Dear Hiring Team,\n\n"
                "I am applying for this role because the work described matches the "
                "experience in my profile. I would welcome the chance to discuss how "
                "I can contribute.\n\n"
                "Sincerely,\nThe applicant"
            )
        return Completion(
            text=text,
            model=model,
            input_tokens=max(1, len(prompt) // 4),
            output_tokens=max(1, len(text) // 4),
        )


def _build_provider(settings: Settings) -> LLMProvider | None:
    """Return a keyless provider when one is configured, else None.

    Real providers need the member's key, so they are built inside `call_model`
    after the single decrypting lookup.
    """
    if settings.ai_provider.strip().lower() == "mock":
        return MockProvider()
    return None


def call_model(
    db: DbSession,
    user: User,
    box: SecretBox,
    settings: Settings,
    *,
    feature: str,
    system: str,
    prompt: str,
    model: str | None = None,
    max_tokens: int | None = None,
    provider_override: LLMProvider | None = None,
) -> Completion:
    """Run one provider call, record usage, and map failures to AppError.

    The decrypting lookup (`get_ai_credential`) appears here and nowhere else.
    """
    if not settings.ai_enabled and provider_override is None:
        raise AppError(503, "ai_disabled", ERROR_MESSAGES["ai_disabled"])

    model_name = model or settings.model_quality or settings.model_fast
    token_cap = max_tokens or settings.ai_max_output_tokens or DEFAULT_MAX_OUTPUT_TOKENS

    provider = provider_override or _build_provider(settings)
    if provider is None:
        credential = get_ai_credential(db, user, box)
        if credential is None:
            raise AppError(409, "ai_key_missing", ERROR_MESSAGES["ai_key_missing"])
        _, api_key = credential
        provider = OpenAICompatibleProvider(
            base_url=settings.ai_base_url,
            api_key=api_key,
            timeout=settings.ai_timeout_seconds,
        )

    started = time.monotonic()
    try:
        result = provider.complete(
            system=system,
            prompt=prompt,
            model=model_name,
            max_tokens=token_cap,
            feature=feature,
        )
    except ProviderFailure as failure:
        latency_ms = int((time.monotonic() - started) * 1000)
        record_ai_usage(
            db,
            user,
            settings.ai_provider or "unknown",
            feature,
            model_name,
            0,
            0,
            latency_ms,
            "failed",
            failure.code,
        )
        raise AppError(
            failure.status_code,
            failure.code,
            ERROR_MESSAGES.get(failure.code, ERROR_MESSAGES["ai_unavailable"]),
        ) from None

    latency_ms = int((time.monotonic() - started) * 1000)
    record_ai_usage(
        db,
        user,
        settings.ai_provider or "unknown",
        feature,
        result.model,
        result.input_tokens,
        result.output_tokens,
        latency_ms,
        "completed",
        None,
    )
    return result
