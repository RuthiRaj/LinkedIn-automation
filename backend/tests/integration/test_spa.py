"""Same-origin SPA serving.

The API and the built frontend must live on one origin, otherwise a
`SameSite=Lax` session cookie is never sent and every request looks signed out.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.base import Base
from app.main import create_app


def make_settings(dist: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        encryption_key=Fernet.generate_key().decode(),
        database_url="sqlite+pysqlite:///:memory:",
        serve_spa=True,
        frontend_dist=str(dist),
    )


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<!doctype html><title>spa shell</title>", encoding="utf-8")
    (root / "assets" / "app.js").write_text("console.log('app')", encoding="utf-8")
    (root / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    return root


def test_client_side_routes_fall_back_to_the_shell(dist: Path) -> None:
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        for path in ("/", "/login", "/app", "/privacy", "/nope/deep/link"):
            response = client.get(path)
            assert response.status_code == 200, path
            assert "spa shell" in response.text


def test_assets_and_root_files_are_served_verbatim(dist: Path) -> None:
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        script = client.get("/assets/app.js")
        assert script.status_code == 200
        assert "console.log" in script.text
        assert client.get("/favicon.svg").status_code == 200


def test_api_and_health_routes_are_not_swallowed_by_the_spa(dist: Path) -> None:
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        config = client.get("/api/v1/config")
        assert config.status_code == 200
        assert config.headers["content-type"].startswith("application/json")
        assert client.get("/api/v1/auth/me").status_code == 401


def test_api_typos_and_missing_assets_are_404_not_html_200(dist: Path) -> None:
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        for path in ("/api/v1/nope", "/api/v1/typo", "/assets/missing.js", "/robots.txt"):
            response = client.get(path)
            assert response.status_code == 404, path
            assert "spa shell" not in response.text


def test_path_traversal_never_escapes_the_dist_directory(dist: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("do-not-serve", encoding="utf-8")
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt"):
            response = client.get(path)
            assert "do-not-serve" not in response.text


def test_served_shell_carries_a_content_security_policy(dist: Path) -> None:
    app = create_app(make_settings(dist))
    Base.metadata.create_all(app.state.engine)

    with TestClient(app) as client:
        response = client.get("/app")
        csp = response.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp


def test_missing_build_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="SERVE_SPA is on"):
        create_app(make_settings(tmp_path / "missing"))
