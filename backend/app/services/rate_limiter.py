"""Rate limiting for API protection.

Phase 3: Rate limiting per phase (auth, import, AI, global), with tests that
exercise the real 429 path and the UI's 429 handling.

Design:
- No process globals: the limiter lives in `app.state.rate_limiter` so tests can
  replace it with a fresh instance.
- Memory-based for dev; Redis optional for prod (not implemented in Phase 3).
- Each bucket has its own config (requests, window).
- Returns 429 with Retry-After header and RFC 7807 problem detail.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import cast

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.errors import AppError


class RateLimitBucket(Enum):
    """Named rate limit buckets."""

    AUTH_START = "auth_start"  # 10/hour/IP
    CSV_IMPORT = "csv_import"  # 3/hour
    AI_GENERATION_USER = "ai_generation_user"  # 10/min per user
    AI_GENERATION_USER_HOURLY = "ai_generation_user_hourly"  # 60/hour per user
    AI_GENERATION_IP = "ai_generation_ip"  # 30/min per IP
    GLOBAL = "global"  # 300 req/min/IP


@dataclass(frozen=True)
class RateLimitConfig:
    """Rate limit configuration for a bucket."""

    requests: int
    window_seconds: int


# Default configurations
RATE_LIMIT_CONFIGS: dict[RateLimitBucket, RateLimitConfig] = {
    RateLimitBucket.AUTH_START: RateLimitConfig(requests=10, window_seconds=3600),
    RateLimitBucket.CSV_IMPORT: RateLimitConfig(requests=3, window_seconds=3600),
    RateLimitBucket.AI_GENERATION_USER: RateLimitConfig(requests=10, window_seconds=60),
    RateLimitBucket.AI_GENERATION_USER_HOURLY: RateLimitConfig(requests=60, window_seconds=3600),
    RateLimitBucket.AI_GENERATION_IP: RateLimitConfig(requests=30, window_seconds=60),
    RateLimitBucket.GLOBAL: RateLimitConfig(requests=300, window_seconds=60),
}


@dataclass(frozen=True)
class RateLimitResult:
    """Result of a rate limit check."""

    allowed: bool
    remaining: int = 0
    retry_after_seconds: int = 0
    bucket: str = ""


class RateLimiter:
    """In-memory rate limiter.

    Stores timestamp buckets in a dict. Not thread-safe for multi-process
    deployments; use RedisRateLimiter (Phase 5) for that.
    """

    def __init__(self) -> None:
        self._buckets: dict[str, list[float]] = {}

    def is_allowed(
        self,
        key: str,
        bucket: RateLimitBucket,
        config: RateLimitConfig | None = None,
    ) -> RateLimitResult:
        """Check if the request is allowed."""
        config = config or RATE_LIMIT_CONFIGS[bucket]
        bucket_key = f"{bucket.value}:{key}"
        now = time.time()
        window_start = now - config.window_seconds

        # Get or create bucket
        if bucket_key not in self._buckets:
            self._buckets[bucket_key] = []

        # Clean old entries
        self._buckets[bucket_key] = [
            timestamp for timestamp in self._buckets[bucket_key] if timestamp > window_start
        ]

        # Check if under limit
        if len(self._buckets[bucket_key]) >= config.requests:
            oldest = min(self._buckets[bucket_key])
            retry_after = int(oldest + config.window_seconds - now) + 1
            return RateLimitResult(
                allowed=False, remaining=0, retry_after_seconds=retry_after, bucket=bucket.value
            )

        # Record this request
        self._buckets[bucket_key].append(now)
        remaining = config.requests - len(self._buckets[bucket_key])
        return RateLimitResult(
            allowed=True, remaining=remaining, retry_after_seconds=0, bucket=bucket.value
        )

    def reset(self) -> None:
        """Reset all buckets (for testing)."""
        self._buckets.clear()


def get_rate_limiter(request: Request) -> RateLimiter:
    """Get the rate limiter from app state."""
    return cast("RateLimiter", request.app.state.rate_limiter)


def build_429_response(result: RateLimitResult) -> JSONResponse:
    """Build a standard 429 response with Retry-After header."""
    headers = {"Retry-After": str(result.retry_after_seconds)}
    return JSONResponse(
        {
            "type": "about:blank",
            "title": "rate_limited",
            "status": 429,
            "detail": "Rate limit exceeded. Please wait before trying again.",
        },
        status_code=429,
        headers=headers,
    )


async def global_rate_limit_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Middleware to apply global rate limiting (300 req/min/IP)."""
    limiter = get_rate_limiter(request)
    client = request.client
    ip = client.host if client else "unknown"

    result = limiter.is_allowed(f"ip:{ip}", RateLimitBucket.GLOBAL)
    if not result.allowed:
        return build_429_response(result)

    response = await call_next(request)
    return response


def rate_limit_dependency(
    bucket: RateLimitBucket,
    config: RateLimitConfig | None = None,
) -> Callable[[Request], Awaitable[None]]:
    """Create a FastAPI dependency that enforces rate limiting for a specific bucket."""

    async def check_rate_limit(request: Request) -> None:
        limiter = get_rate_limiter(request)
        client = request.client
        ip = client.host if client else "unknown"

        # Determine key based on bucket
        if bucket in {
            RateLimitBucket.AI_GENERATION_USER,
            RateLimitBucket.AI_GENERATION_USER_HOURLY,
        }:
            # For AI generation, prefer user ID from session if available
            # The session is available via request.state.session (set by SessionMiddleware)
            user_id = getattr(request.state, "session", None)
            if user_id and hasattr(user_id, "user") and user_id.user:
                key = f"user:{user_id.user.id}"
            else:
                key = f"ip:{ip}"
        else:
            key = f"ip:{ip}"

        result = limiter.is_allowed(key, bucket, config)
        if not result.allowed:
            raise AppError(
                429,
                "rate_limited",
                "Rate limit exceeded. Please wait before trying again.",
                retry_after=result.retry_after_seconds,
            )

    return check_rate_limit


def create_rate_limiter() -> RateLimiter:
    """Factory to create a rate limiter instance for app.state."""
    return RateLimiter()
