"""AI provider service layer.

Phase 3: Provider-agnostic BYO key encryption, usage recording, model names from env.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.models.ai import AICredential, AIUsageEvent

if TYPE_CHECKING:
    from app.db.models.user import User


# Regex to scan for leaked keys in responses (basic patterns)
KEY_PATTERNS = [
    re.compile(r"sk-[a-zA-Z0-9]{32,}"),  # OpenAI-style
    re.compile(r"sk-ant-api03-[a-zA-Z0-9\-_]+"),  # Anthropic-style
    re.compile(r"sk-live-[a-zA-Z0-9]{20,}"),  # Stripe-style (as example)
    re.compile(r"xoxb-[0-9]{10,}-[0-9]{10,}-[a-zA-Z0-9]{20,}"),  # Slack bot token
    re.compile(r"Bearer\s+[a-zA-Z0-9\-_]{20,}"),  # Bearer tokens
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),  # Groq
    re.compile(r"AIza[A-Za-z0-9_\-]{20,}"),  # Google / Gemini
    re.compile(r"sk-or-v1-[A-Za-z0-9]{32,}"),  # OpenRouter
]


def _mask_key(key: str) -> str:
    """Return the last 4 characters for display."""
    return key[-4:] if len(key) >= 4 else "****"


def _encrypt_key(box: SecretBox, key: str) -> bytes:
    """Encrypt the API key."""
    return box.encrypt(key)


def _decrypt_key(box: SecretBox, encrypted: bytes) -> str:
    """Decrypt the API key (internal use only)."""
    return box.decrypt(encrypted)


def scan_for_key_leaks(text: str) -> list[str]:
    """Scan text for potential API key patterns.

    Returns list of pattern names that matched.
    """
    matches = []
    for i, pattern in enumerate(KEY_PATTERNS):
        if pattern.search(text):
            matches.append(f"pattern_{i}")
    return matches


def upsert_ai_credential(
    db: DbSession,
    user: User,
    box: SecretBox,
    api_key: str,
    *,
    commit: bool = True,
) -> AICredential:
    """Store or rotate the user's AI credential.

    The key is encrypted before storage. Returns the credential row.
    """
    credential = db.scalar(select(AICredential).where(AICredential.user_id == user.id))

    key_hint = _mask_key(api_key)
    encrypted = _encrypt_key(box, api_key)

    if credential:
        credential.api_key_enc = encrypted
        credential.key_hint = key_hint
        credential.rotated_at = datetime.now(UTC)
    else:
        credential = AICredential(
            user_id=user.id,
            api_key_enc=encrypted,
            key_hint=key_hint,
        )
        db.add(credential)

    if commit:
        db.commit()
        db.refresh(credential)

    return credential


def get_ai_credential_metadata(
    db: DbSession,
    user: User,
) -> AICredential | None:
    """Return the credential row without decrypting the key.

    Metadata-only callers (for example GET /ai/credential) must use this so a
    read of the hint never puts the plaintext key in process memory.
    """
    return db.scalar(select(AICredential).where(AICredential.user_id == user.id))


def get_ai_credential(
    db: DbSession,
    user: User,
    box: SecretBox,
) -> tuple[AICredential, str] | None:
    """Get the user's AI credential and decrypt the key.

    Returns (credential, decrypted_key) or None if not set.
    """
    credential = db.scalar(select(AICredential).where(AICredential.user_id == user.id))
    if not credential:
        return None

    decrypted = _decrypt_key(box, credential.api_key_enc)
    return credential, decrypted


def delete_ai_credential(
    db: DbSession,
    user: User,
    *,
    commit: bool = True,
) -> bool:
    """Delete the user's AI credential.

    Returns True if a credential was deleted.
    """
    credential = db.scalar(select(AICredential).where(AICredential.user_id == user.id))
    if not credential:
        return False

    db.delete(credential)
    if commit:
        db.commit()
    return True


def record_ai_usage(
    db: DbSession,
    user: User,
    provider: str,
    feature: str,
    model: str,
    input_tokens: int,
    output_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "completed",
    error_code: str | None = None,
    *,
    commit: bool = True,
) -> AIUsageEvent:
    """Record an AI usage event.

    No prompts or responses are stored - only metadata.
    """
    event = AIUsageEvent(
        user_id=user.id,
        provider=provider,
        feature=feature,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        status=status,
        error_code=error_code,
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    return event


def get_ai_usage_events(
    db: DbSession,
    user: User,
    limit: int = 100,
    offset: int = 0,
) -> list[AIUsageEvent]:
    """Get AI usage events for a user."""
    return list(
        db.scalars(
            select(AIUsageEvent)
            .where(AIUsageEvent.user_id == user.id)
            .order_by(AIUsageEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def validate_ai_config(settings: Settings) -> None:
    """Validate AI configuration at startup.

    Called from app lifespan. Raises RuntimeError if AI is enabled but misconfigured.
    """
    if settings.ai_enabled:
        if not settings.ai_base_url:
            raise RuntimeError("AI_BASE_URL is required when AI_PROVIDER is set")
        if not settings.model_fast or not settings.model_quality:
            raise RuntimeError("MODEL_FAST and MODEL_QUALITY are required when AI_PROVIDER is set")
