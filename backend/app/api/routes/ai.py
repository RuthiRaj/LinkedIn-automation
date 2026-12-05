"""AI provider routes.

Phase 3: Write-only masked key entry, never returned by any endpoint,
model names from env, ai_usage_events recording.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.deps import (
    CsrfProtected,
    DbDep,
    SecretBoxDep,
    SettingsDep,
    UserDep,
)
from app.schemas.ai import AIConfigOut, AICredentialCreate, AICredentialOut, AIUsageEventOut
from app.services.ai import (
    delete_ai_credential,
    get_ai_credential,
    get_ai_usage_events,
    upsert_ai_credential,
)

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/credential", response_model=AICredentialOut | None)
def get_credential(
    user: UserDep,
    db: DbDep,
    box: SecretBoxDep,
) -> AICredentialOut | None:
    """Get the user's AI credential metadata (hint only, never the key)."""
    result = get_ai_credential(db, user, box)
    if not result:
        return None
    credential, _ = result
    return AICredentialOut(
        id=str(credential.id),
        key_hint=credential.key_hint,
        rotated_at=credential.rotated_at.isoformat(),
    )


@router.put("/credential", response_model=AICredentialOut, dependencies=[CsrfProtected])
def set_credential(
    payload: AICredentialCreate,
    user: UserDep,
    db: DbDep,
    box: SecretBoxDep,
) -> AICredentialOut:
    """Set or rotate the user's AI API key.

    The key is encrypted at rest. Only the hint is returned.
    """
    credential = upsert_ai_credential(db, user, box, payload.api_key)
    return AICredentialOut(
        id=str(credential.id),
        key_hint=credential.key_hint,
        rotated_at=credential.rotated_at.isoformat(),
    )


@router.delete("/credential", status_code=204, dependencies=[CsrfProtected])
def remove_credential(
    user: UserDep,
    db: DbDep,
) -> None:
    """Delete the user's AI credential."""
    delete_ai_credential(db, user)


@router.get("/usage", response_model=list[AIUsageEventOut])
def list_usage(
    user: UserDep,
    db: DbDep,
    limit: int = 100,
    offset: int = 0,
) -> list[AIUsageEventOut]:
    """Get the user's AI usage events."""
    events = get_ai_usage_events(db, user, limit=limit, offset=offset)
    return [
        AIUsageEventOut(
            id=str(e.id),
            provider=e.provider,
            feature=e.feature,
            model=e.model,
            input_tokens=e.input_tokens,
            output_tokens=e.output_tokens,
            latency_ms=e.latency_ms,
            status=e.status,
            error_code=e.error_code,
            created_at=e.created_at.isoformat(),
        )
        for e in events
    ]


@router.get("/config")
def get_ai_config(
    settings: SettingsDep,
) -> AIConfigOut:
    """Get AI configuration (public, no secrets).

    Returns the provider name and model names from env.
    """
    if settings.ai_enabled:
        return AIConfigOut(
            ai_enabled=True,
            provider=settings.ai_provider,
            base_url=settings.ai_base_url,
            model_fast=settings.model_fast,
            model_quality=settings.model_quality,
        )
    return AIConfigOut(
        ai_enabled=False,
        provider="none",
        model_fast="",
        model_quality="",
    )
