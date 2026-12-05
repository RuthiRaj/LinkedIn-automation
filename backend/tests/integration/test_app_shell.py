from __future__ import annotations

from fastapi.testclient import TestClient


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_reports_ready(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_public_config_exposes_no_secrets(client: TestClient) -> None:
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    body = response.json()
    assert body["environment"] == "test"
    assert body["linkedin_configured"] is True
    assert body["ai_enabled"] is False
    # No app-funded quota exists any more: AI is bring-your-own-key only.
    assert "quota" not in body
    assert "client_secret" not in response.text
    assert "encryption" not in response.text.lower()


def test_unknown_route_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/nope").status_code == 404


def test_oversized_body_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/logout",
        content=b"x" * 5_000_000,
        headers={"Content-Type": "application/json", "Content-Length": "5000000"},
    )
    assert response.status_code == 413
    assert response.json()["title"] == "payload_too_large"


def test_security_headers_are_present(client: TestClient) -> None:
    response = client.get("/api/v1/config")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"


def test_docs_are_available_outside_production(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200


def test_cors_allows_the_configured_origin_only(client: TestClient) -> None:
    allowed = client.get("/api/v1/config", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

    denied = client.get("/api/v1/config", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_production_app_hides_docs() -> None:
    from cryptography.fernet import Fernet

    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        _env_file=None,
        environment="prod",
        encryption_key=Fernet.generate_key().decode(),
        database_url="sqlite+pysqlite:///:memory:",
        app_base_url="https://app.example.test",
        api_base_url="https://api.example.test",
        allowed_origins="https://app.example.test",
        linkedin_client_id="id",
        linkedin_client_secret="secret",
        linkedin_redirect_uri="https://api.example.test/api/v1/auth/linkedin/callback",
    )
    application = create_app(settings)
    from app.db.base import Base

    Base.metadata.create_all(application.state.engine)
    with TestClient(application) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
