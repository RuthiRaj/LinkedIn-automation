"""Public runtime configuration for the SPA. No secrets, ever."""

from __future__ import annotations

from fastapi import APIRouter

from app.deps import SettingsDep
from app.schemas.auth import ConfigOut

router = APIRouter(tags=["meta"])


@router.get("/config", response_model=ConfigOut)
def public_config(settings: SettingsDep) -> ConfigOut:
    return ConfigOut(
        environment=settings.environment,
        demo_enabled=settings.demo_enabled,
        publish_enabled=settings.publish_enabled,
        ai_enabled=settings.ai_enabled,
        linkedin_configured=bool(settings.linkedin_client_id and settings.linkedin_client_secret),
    )
