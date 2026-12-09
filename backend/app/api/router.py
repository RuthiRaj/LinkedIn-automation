from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import ai, auth, job, meta, network, outreach

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(meta.router)
api_router.include_router(auth.router)
api_router.include_router(network.router)
api_router.include_router(ai.router)
api_router.include_router(job.router)  # /jobs routes
api_router.include_router(job.profile_router)  # /profile routes
api_router.include_router(outreach.router)  # /outreach routes
