"""Tenant scoping helpers.

Every query over tenant-owned data goes through `scoped()`. Phase 2 adds a test
that fails if a model with a `user_id` column is queried directly in a route.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session as DbSession

from app.db.models.user import User
from app.errors import AppError


def scoped[ModelT](model: type[ModelT], user: User) -> Select[ModelT]:
    column = getattr(model, "user_id", None)
    if column is None:
        raise TypeError(f"{model.__name__} is not tenant-owned")
    return select(model).where(column == user.id)


def get_or_404[ModelT](
    db: DbSession,
    model: type[ModelT],
    user: User,
    entity_id: uuid.UUID,
) -> ModelT:
    """Return the entity or 404. A miss must never reveal that the row exists."""
    id_column: Any = model.id  # type: ignore[attr-defined]
    entity = db.scalar(scoped(model, user).where(id_column == entity_id))
    if entity is None:
        raise AppError(404, "not_found", "Not found.")
    return entity
