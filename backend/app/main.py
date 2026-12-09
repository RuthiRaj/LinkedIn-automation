"""Application factory.

Run with: uvicorn app.main:create_app --factory
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.api.routes import health
from app.config import Settings, get_settings
from app.core.crypto import SecretBox
from app.core.headers import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.logging import configure_logging
from app.db.session import create_engine_from_settings, create_session_factory
from app.errors import AppError, app_error_handler, problem_response
from app.services.rate_limiter import create_rate_limiter, global_rate_limit_middleware


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    access_logger = configure_logging("INFO")
    engine = create_engine_from_settings(app_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Startup: validate AI config if enabled
        if app_settings.ai_enabled:
            if not app_settings.ai_base_url:
                raise RuntimeError("AI_BASE_URL is required when AI_PROVIDER is set")
            if not app_settings.model_fast or not app_settings.model_quality:
                raise RuntimeError(
                    "MODEL_FAST and MODEL_QUALITY are required when AI_PROVIDER is set"
                )
        yield
        engine.dispose()

    app = FastAPI(
        title="LinkedIn Copilot API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if app_settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if app_settings.is_production else "/openapi.json",
    )

    app.state.settings = app_settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.secret_box = SecretBox(app_settings.fernet_keys)
    app.state.access_logger = access_logger
    app.state.rate_limiter = create_rate_limiter()
    # Tests may install a scripted provider; production leaves it unset and the
    # real (or mock) provider is built inside the service.
    app.state.llm_provider = None

    # Added inner-to-outer; CORS is last so it also decorates error responses.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=app_settings.max_request_bytes)
    app.add_middleware(SecurityHeadersMiddleware, settings=app_settings)
    app.add_middleware(RequestContextMiddleware)
    app.middleware("http")(global_rate_limit_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)

    app.include_router(health.router)
    app.include_router(api_router)

    if app_settings.serve_spa:
        _mount_spa(app, app_settings)

    return app


def _mount_spa(app: FastAPI, settings: Settings) -> None:
    """Serve the built SPA from the same origin as the API.

    Same-origin is what makes a `SameSite=Lax` session cookie work. A split
    deployment needs a reverse proxy that presents the API under the web
    origin; see `infra/vercel.json`.
    """
    dist = Path(settings.frontend_dist).resolve()
    index_file = dist / "index.html"
    if not index_file.is_file():
        raise RuntimeError(f"SERVE_SPA is on but {index_file} does not exist")

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    reserved = ("api/", "healthz", "readyz")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        # Never let the shell answer an API typo with HTML 200.
        if full_path.startswith(reserved):
            raise HTTPException(status_code=404)
        candidate = (dist / full_path).resolve() if full_path else index_file
        # Containment first, then existence: a traversal never reaches is_file.
        if full_path and candidate.is_relative_to(dist) and candidate.is_file():
            return FileResponse(candidate)
        # A request for a file must 404, not silently become the SPA shell.
        if full_path.startswith("assets/") or Path(full_path).suffix:
            raise HTTPException(status_code=404)
        return FileResponse(index_file)


async def _validation_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return problem_response(
        status_code=422,
        code="validation_error",
        message="Some submitted values were invalid.",
    )
