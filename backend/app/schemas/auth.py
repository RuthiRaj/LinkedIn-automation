from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    name: str | None
    email: str | None
    picture_url: str | None
    timezone: str


class MeOut(BaseModel):
    user: UserOut
    csrf_token: str
    linkedin_connected: bool


class ConfigOut(BaseModel):
    environment: str
    demo_enabled: bool
    publish_enabled: bool
    ai_enabled: bool
    linkedin_configured: bool
