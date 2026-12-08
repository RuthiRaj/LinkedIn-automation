from __future__ import annotations

import pytest

from app.core.logging import redact

SECRETS = [
    ("Bearer AQVverysecrettokenvalue123", "Bearer ***"),
    ("sk-ant-api03-abcdefghijklmnop", "sk-ant-***"),
    ("access_token=AQVabc123&expires_in=5184000", "access_token=***&expires_in=5184000"),
    ("refresh_token=AQVrefresh", "refresh_token=***"),
    ("client_secret=super-secret-value", "client_secret=***"),
    ("code=AQVauthcode", "code=***"),
    ("authorization: Bearer abc.def.ghi", "authorization: Bearer ***"),
    ("Cookie: lc_session=abc123", "Cookie: ***"),
    # JSON bodies are a real log-leak path, so quoted key/value must match too.
    ('{"access_token":"AQVjson123"}', '{"access_token":"***"}'),
]


@pytest.mark.parametrize("raw,expected", SECRETS)
def test_known_secret_shapes_are_redacted(raw: str, expected: str) -> None:
    assert redact(raw) == expected


def test_harmless_text_is_untouched() -> None:
    line = "GET /api/v1/auth/me -> 200 12.4ms rid=abc"
    assert redact(line) == line


def test_bearer_keeps_the_scheme_for_readability() -> None:
    assert redact("Authorization: Bearer xyz123") == "Authorization: Bearer ***"


@pytest.mark.parametrize(
    "raw",
    ["gsk_abcdef123456", "AIzaSyA1234567890abcdef", "sk-or-v1-abcdef123456"],
)
def test_provider_key_prefixes_are_redacted(raw: str) -> None:
    assert raw not in redact(f"key {raw} leaked")


def test_generic_sk_key_is_redacted() -> None:
    # OpenAI-style keys that are not sk-ant-/sk-or- must still be masked.
    raw = "sk" + "-" + "abcdefghijklmnopqrstuvwxyz012345"
    assert redact(f"leaked {raw}") == "leaked sk-***"
