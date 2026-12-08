"""Tests for the rate limiter service (Phase 3)."""

from __future__ import annotations

import time
from unittest.mock import MagicMock

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse

from app.services.rate_limiter import (
    RateLimitBucket,
    RateLimitConfig,
    RateLimiter,
    RateLimitResult,
    build_429_response,
    create_rate_limiter,
    get_rate_limiter,
    global_rate_limit_middleware,
    rate_limit_dependency,
)


class TestRateLimiter:
    """Core rate limiter logic tests."""

    def test_allows_within_limit(self) -> None:
        limiter = RateLimiter()
        result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        assert result.allowed is True
        assert result.remaining == 9
        assert result.retry_after_seconds == 0

    def test_tracks_separate_keys(self) -> None:
        limiter = RateLimiter()
        limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        result_user2 = limiter.is_allowed("user:2", RateLimitBucket.AUTH_START)
        assert result_user2.remaining == 9  # separate bucket per key

    def test_tracks_separate_buckets(self) -> None:
        limiter = RateLimiter()
        limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        result_ai = limiter.is_allowed("user:1", RateLimitBucket.AI_GENERATION_USER)
        assert result_ai.remaining == 9  # separate bucket per type

    def test_hourly_ai_bucket_is_independent_of_minute_bucket(self) -> None:
        limiter = RateLimiter()
        minute = limiter.is_allowed("user:1", RateLimitBucket.AI_GENERATION_USER)
        hourly = limiter.is_allowed("user:1", RateLimitBucket.AI_GENERATION_USER_HOURLY)
        assert minute.remaining == 9
        assert hourly.remaining == 59

    def test_hourly_ai_bucket_blocks_after_sixty(self) -> None:
        limiter = RateLimiter()
        for _ in range(60):
            assert limiter.is_allowed("user:1", RateLimitBucket.AI_GENERATION_USER_HOURLY).allowed
        blocked = limiter.is_allowed("user:1", RateLimitBucket.AI_GENERATION_USER_HOURLY)
        assert blocked.allowed is False
        assert blocked.retry_after_seconds > 0

    def test_blocks_when_exhausted(self) -> None:
        limiter = RateLimiter()
        # AUTH_START allows 10 requests
        for _ in range(10):
            result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
            assert result.allowed is True
        # 11th should be blocked
        result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        assert result.allowed is False
        assert result.retry_after_seconds > 0
        assert result.remaining == 0

    def test_respects_window_reset(self) -> None:
        limiter = RateLimiter()
        # Use a tiny window
        config = RateLimitConfig(requests=2, window_seconds=1)
        for _ in range(2):
            result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START, config)
            assert result.allowed is True
        # 3rd blocked
        result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START, config)
        assert result.allowed is False
        # wait for window
        time.sleep(1.1)
        result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START, config)
        assert result.allowed is True

    def test_reset_clears_all(self) -> None:
        limiter = RateLimiter()
        for _ in range(10):
            limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        limiter.reset()
        result = limiter.is_allowed("user:1", RateLimitBucket.AUTH_START)
        assert result.allowed is True
        assert result.remaining == 9

    def test_uses_monotonic_clock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.services.rate_limiter.time.monotonic", lambda: 1000.0)

        def fail_wall_clock() -> float:
            raise AssertionError("rate limiter must not read the wall clock")

        monkeypatch.setattr("app.services.rate_limiter.time.time", fail_wall_clock)
        limiter = RateLimiter()
        assert limiter.is_allowed("user:1", RateLimitBucket.AUTH_START).allowed is True

    def test_prunes_stale_bucket_keys(self, monkeypatch: pytest.MonkeyPatch) -> None:
        now = {"value": 1000.0}
        monkeypatch.setattr("app.services.rate_limiter.time.monotonic", lambda: now["value"])
        limiter = RateLimiter()
        config = RateLimitConfig(requests=5, window_seconds=10)

        limiter.is_allowed("old-ip", RateLimitBucket.GLOBAL, config)
        assert "global:old-ip" in limiter._buckets

        # Move past the widest window plus the sweep interval. The next request
        # runs the stale sweep and must remove the idle key.
        now["value"] += 3661
        limiter.is_allowed("new-ip", RateLimitBucket.GLOBAL, config)
        assert "global:old-ip" not in limiter._buckets
        assert "global:new-ip" in limiter._buckets


class TestBuild429Response:
    """Tests for 429 response builder."""

    def test_includes_retry_after_header(self) -> None:
        result = RateLimitResult(allowed=False, remaining=0, retry_after_seconds=45, bucket="test")
        response = build_429_response(result)
        assert isinstance(response, JSONResponse)
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "45"

    def test_includes_problem_detail(self) -> None:
        result = RateLimitResult(allowed=False, remaining=0, retry_after_seconds=10, bucket="test")
        response = build_429_response(result)
        assert response.body is not None
        import json

        body = json.loads(response.body)  # type: ignore[arg-type]
        assert body["title"] == "rate_limited"
        assert body["status"] == 429
        assert "Rate limit exceeded" in body["detail"]


class TestGetRateLimiter:
    """Tests for the app.state accessor."""

    def test_returns_limiter_from_app_state(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_request.app.state.rate_limiter = mock_limiter

        result = get_rate_limiter(mock_request)
        assert result is mock_limiter


class TestGlobalRateLimitMiddleware:
    """Tests for the global middleware."""

    @pytest.mark.asyncio
    async def test_allows_under_global_limit(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=True, remaining=299, retry_after_seconds=0, bucket="global"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"

        async def call_next(request: Request) -> JSONResponse:
            return JSONResponse({"ok": True}, status_code=200)

        response = await global_rate_limit_middleware(mock_request, call_next)
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_blocks_over_global_limit(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=False, remaining=0, retry_after_seconds=30, bucket="global"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"

        async def call_next(request: Request) -> JSONResponse:
            return JSONResponse({"ok": True}, status_code=200)

        response = await global_rate_limit_middleware(mock_request, call_next)
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "30"


class TestRateLimitDependency:
    """Tests for the FastAPI dependency factory."""

    @pytest.mark.asyncio
    async def test_allows_when_under_limit(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=True, remaining=5, retry_after_seconds=0, bucket="test"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"

        dep = rate_limit_dependency(RateLimitBucket.AUTH_START)
        # Should not raise
        await dep(mock_request)

    @pytest.mark.asyncio
    async def test_raises_app_error_when_over_limit(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=False, remaining=0, retry_after_seconds=60, bucket="auth_start"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"

        dep = rate_limit_dependency(RateLimitBucket.AUTH_START)
        from app.errors import AppError

        with pytest.raises(AppError) as exc:
            await dep(mock_request)
        assert exc.value.status_code == 429
        assert exc.value.code == "rate_limited"
        assert exc.value.retry_after == 60

    @pytest.mark.asyncio
    async def test_uses_user_key_for_ai_generation(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=True, remaining=5, retry_after_seconds=0, bucket="ai_generation_user"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"
        # Simulate session with user
        mock_session = MagicMock()
        mock_session.user.id = "user-123"
        mock_request.state.session = mock_session

        dep = rate_limit_dependency(RateLimitBucket.AI_GENERATION_USER)
        await dep(mock_request)
        # Verify the key used was user:user-123
        mock_limiter.is_allowed.assert_called_once()
        args, _ = mock_limiter.is_allowed.call_args
        assert args[0] == "user:user-123"

    @pytest.mark.asyncio
    async def test_uses_user_key_for_hourly_ai_generation(self) -> None:
        mock_request = MagicMock(spec=Request)
        mock_limiter = MagicMock(spec=RateLimiter)
        mock_limiter.is_allowed.return_value = RateLimitResult(
            allowed=True, remaining=59, retry_after_seconds=0, bucket="ai_generation_user_hourly"
        )
        mock_request.app.state.rate_limiter = mock_limiter
        mock_request.client.host = "127.0.0.1"
        mock_session = MagicMock()
        mock_session.user.id = "user-123"
        mock_request.state.session = mock_session

        dep = rate_limit_dependency(RateLimitBucket.AI_GENERATION_USER_HOURLY)
        await dep(mock_request)
        mock_limiter.is_allowed.assert_called_once()
        args, _ = mock_limiter.is_allowed.call_args
        assert args[0] == "user:user-123"


class TestCreateRateLimiter:
    """Factory function test."""

    def test_returns_rate_limiter_instance(self) -> None:
        limiter = create_rate_limiter()
        assert isinstance(limiter, RateLimiter)
