"""Request-body limit and security-header behaviour.

The body cap must apply to the byte stream, not just `Content-Length`, or a
chunked upload walks straight past it.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.headers import BodySizeLimitMiddleware


def make_app(limit: int) -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        body = await request.body()
        return {"length": len(body)}

    app.add_middleware(BodySizeLimitMiddleware, max_bytes=limit)
    return app


def test_declared_oversized_body_is_rejected() -> None:
    client = TestClient(make_app(1_000))
    response = client.post("/echo", content=b"x" * 5_000)
    assert response.status_code == 413
    assert response.json()["title"] == "payload_too_large"


def test_chunked_body_is_capped_while_streaming() -> None:
    client = TestClient(make_app(1_000))

    def chunks() -> Iterator[bytes]:
        for _ in range(50):
            yield b"x" * 100

    response = client.post("/echo", content=chunks())
    assert response.status_code == 413
    assert response.json()["title"] == "payload_too_large"


def test_negative_content_length_is_rejected() -> None:
    client = TestClient(make_app(1_000))
    response = client.post(
        "/echo", content=b"", headers={"Content-Length": "-1", "Content-Type": "text/plain"}
    )
    assert response.status_code == 400
    assert response.json()["title"] == "invalid_content_length"


def test_body_within_the_limit_is_accepted() -> None:
    client = TestClient(make_app(1_000))
    response = client.post("/echo", content=b"x" * 500)
    assert response.status_code == 200
    assert response.json() == {"length": 500}
