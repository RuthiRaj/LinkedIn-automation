"""Security headers and request-size limits.

The API is locked down with `default-src 'none'`. When this process also serves
the built SPA (`SERVE_SPA=true`, the default single-origin deployment), the
shell needs a real CSP of its own — otherwise the only XSS mitigation would be a
hosting layer that is not there.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings

NextCall = Callable[[Request], Awaitable[Response]]

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

#: The SPA is a Vite build: external scripts and styles only. `img-src https:`
#: is required for LinkedIn profile pictures; `connect-src 'self'` keeps every
#: API call on this origin (the Vercel split uses an /api rewrite).
SPA_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "object-src 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(self, request: Request, call_next: NextCall) -> Response:
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "no-referrer")
        headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")

        path = request.url.path
        if path.startswith("/api/"):
            headers.setdefault("Content-Security-Policy", API_CSP)
            headers.setdefault("Cache-Control", "no-store")
        elif self._settings.serve_spa:
            headers.setdefault("Content-Security-Policy", SPA_CSP)
            # Hashed assets may be cached; the shell and deep links may not.
            if "." not in path.rsplit("/", 1)[-1]:
                headers.setdefault("Cache-Control", "no-cache")
        if self._settings.secure_cookies:
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a request id and emit one structured access log line."""

    async def dispatch(self, request: Request, call_next: NextCall) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        duration_ms = (time.perf_counter() - started) * 1000
        logger = request.app.state.access_logger
        logger.info(
            "%s %s -> %s %.1fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """Reject oversized bodies, including chunked uploads.

    Checking only `Content-Length` is trivially bypassed with
    `Transfer-Encoding: chunked`, so the limit is enforced on the byte stream
    too. The header check remains as a fast path. This is pure ASGI rather than
    `BaseHTTPMiddleware` so it sees the body before it is buffered.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        declared = [value for name, value in scope["headers"] if name == b"content-length"]
        if len(declared) > 1:
            await _reject(
                scope, receive, send, 400, "invalid_content_length", "Duplicate Content-Length"
            )
            return
        if declared:
            try:
                length = int(declared[0])
            except ValueError:
                await _reject(
                    scope, receive, send, 400, "invalid_content_length", "Malformed Content-Length"
                )
                return
            if length < 0:
                await _reject(
                    scope, receive, send, 400, "invalid_content_length", "Negative Content-Length"
                )
                return
            if length > self._max_bytes:
                await _too_large(scope, receive, send, self._max_bytes)
                return

        seen = 0
        response_started = False

        async def counting_receive() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self._max_bytes:
                    raise _BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self._app(scope, counting_receive, tracking_send)
        except _BodyTooLarge:
            # If the app already began responding, the body was accepted; there
            # is no safe way to replace the response, so let the connection end.
            if not response_started:
                await _too_large(scope, receive, send, self._max_bytes)


async def _too_large(scope: Scope, receive: Receive, send: Send, limit: int) -> None:
    await _reject(
        scope,
        receive,
        send,
        413,
        "payload_too_large",
        f"Request body exceeds {limit} bytes",
    )


async def _reject(
    scope: Scope,
    receive: Receive,
    send: Send,
    status: int,
    code: str,
    detail: str,
) -> None:
    response = JSONResponse(
        {"type": "about:blank", "title": code, "status": status, "detail": detail},
        status_code=status,
        media_type="application/problem+json",
    )
    await response(scope, receive, send)
