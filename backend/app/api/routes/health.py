"""Liveness and readiness probes for Render/Fly health checks."""

from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.deps import DbDep

router = APIRouter(tags=["ops"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(db: DbDep, response: Response) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ready"}
