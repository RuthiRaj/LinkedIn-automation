"""Structured logging with secret redaction.

Prompts, responses, tokens and cookies must never reach a log sink. Redaction is
applied to the final formatted line, so it also catches values interpolated into
log arguments.
"""

from __future__ import annotations

import logging
import re

_REDACTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Provider key prefixes, so a pasted key never survives in a log line.
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}"), "sk-ant-***"),
    (re.compile(r"sk-or-[A-Za-z0-9_\-]{6,}"), "sk-or-***"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "sk-***"),
    (re.compile(r"gsk_[A-Za-z0-9]{6,}"), "gsk_***"),
    (re.compile(r"AIza[A-Za-z0-9_\-]{10,}"), "AIza***"),
    # `Authorization: Bearer …` -> keep the scheme, drop the credential.
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]+"), r"\1 ***"),
    # `Authorization: …` without a scheme.
    (re.compile(r"(?i)\b(authorization)(\s*[:=]\s*)(?!bearer\b)[^\s\"',]+"), r"\1\2***"),
    # key=value and key: value, quoted or bare (query strings and JSON bodies).
    (
        re.compile(
            r"(?i)\b(access_token|refresh_token|client_secret|code_verifier|code|api_key)"
            r"([\"']?\s*[:=]\s*[\"']?)([^\"',\s&}]+)"
        ),
        r"\1\2***",
    ),
    (
        re.compile(r"(?i)\b(cookie|x-csrf-token)(\"?\s*[:=]\s*\"?)[^\"',\s]+"),
        r"\1\2***",
    ),
)


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


_HANDLER_MARKER = "_linkedin_copilot_redacting"
_configured = False


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Install redacting logging once per process.

    Building a second app (tests, a second worker in-process) must not wipe the
    handlers that pytest or uvicorn already installed, so this is idempotent and
    adds rather than replaces.
    """
    global _configured

    access = logging.getLogger("app.access")
    if _configured:
        return access

    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    setattr(handler, _HANDLER_MARKER, True)

    root = logging.getLogger()
    if not any(getattr(existing, _HANDLER_MARKER, False) for existing in root.handlers):
        root.addHandler(handler)
    root.setLevel(level)

    access.handlers = [handler]
    access.setLevel(level)
    access.propagate = False

    # uvicorn's own access log duplicates ours and is not redacted.
    logging.getLogger("uvicorn.access").disabled = True
    _configured = True
    return access
