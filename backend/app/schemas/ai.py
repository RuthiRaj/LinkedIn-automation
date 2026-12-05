"""AI provider schemas.

Phase 3: Write-only masked key entry, never returned by any endpoint.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AICredentialCreate(BaseModel):
    """Set or update the user's AI API key.

    The key is encrypted at rest. Only the last 4 chars (the hint) are ever
    returned. The raw key is write-only and never echoed back.
    """

    api_key: str = Field(..., min_length=16, description="AI provider API key")


class AICredentialOut(BaseModel):
    """Credential metadata returned to the user."""

    id: str
    key_hint: str
    rotated_at: str


class AIUsageEventOut(BaseModel):
    """AI usage event for analytics."""

    id: str
    provider: str
    feature: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    status: str
    error_code: str | None
    created_at: str


class AIConfigOut(BaseModel):
    """AI configuration for the frontend."""

    ai_enabled: bool
    provider: str | None = None
    model_fast: str | None = None
    model_quality: str | None = None
    base_url: str | None = None
