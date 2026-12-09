"""Tenancy matrix for the Network CRM.

Every route that accepts a tenant-owned ID is replayed as a second member
against the first member's row and must answer 404. The inventory test fails if
a new ID-bearing route is added without a case here.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models.outreach import OutreachDraft
from tests.conftest import FakeLinkedIn
from tests.integration.test_network import (
    csv_body,
    first_connection,
    import_rows,
    login,
    upload,
)

TENANT_PARAMS = frozenset(
    {"connection_id", "import_id", "tag_id", "job_id", "artifact_id", "outreach_id"}
)

CASES: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
    # Phase 2: Network CRM
    ("GET", "/api/v1/connections/{connection_id}", None),
    ("PATCH", "/api/v1/connections/{connection_id}", {"status": "archived"}),
    ("DELETE", "/api/v1/connections/{connection_id}", None),
    ("GET", "/api/v1/connections/{connection_id}/notes", None),
    ("POST", "/api/v1/connections/{connection_id}/notes", {"body": "hello"}),
    ("PUT", "/api/v1/connections/{connection_id}/tags", {"tag_ids": []}),
    ("DELETE", "/api/v1/imports/{import_id}", None),
    ("PATCH", "/api/v1/tags/{tag_id}", {"name": "Renamed"}),
    ("DELETE", "/api/v1/tags/{tag_id}", None),
    # Phase 3: Job Tracker
    ("GET", "/api/v1/jobs/{job_id}", None),
    ("PATCH", "/api/v1/jobs/{job_id}", {"role_title": "Updated Title"}),
    ("DELETE", "/api/v1/jobs/{job_id}", None),
    ("GET", "/api/v1/jobs/{job_id}/artifacts", None),
    ("POST", "/api/v1/jobs/{job_id}/artifacts", {"kind": "cover_letter", "profile_id": None}),
    ("GET", "/api/v1/jobs/artifacts/{artifact_id}", None),
    # Phase 4A: Outreach Drafter
    ("GET", "/api/v1/outreach/{outreach_id}", None),
    ("DELETE", "/api/v1/outreach/{outreach_id}", None),
)


@pytest.fixture
def matrix(app: Any, fake_linkedin: FakeLinkedIn, db: Session) -> dict[str, Any]:
    owner, owner_headers = login(
        app, fake_linkedin, sub="matrix-owner", email="matrix-owner@example.test"
    )
    imported = import_rows(owner, owner_headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(owner)
    tag = owner.post("/api/v1/tags", json={"name": "Owner tag"}, headers=owner_headers).json()

    # Create a job for Phase 3 tenancy tests
    job_resp = owner.post(
        "/api/v1/jobs",
        json={"role_title": "Test Role", "company": "Test Company"},
        headers=owner_headers,
    )
    job = job_resp.json()

    # Create an artifact for Phase 3 tenancy tests
    artifact_resp = owner.post(
        f"/api/v1/jobs/{job['id']}/artifacts",
        json={"kind": "cover_letter", "profile_id": None},
        headers=owner_headers,
    )
    artifact = artifact_resp.json()

    # Outreach rows need AI; create one directly so the matrix can replay it
    # without a provider call.
    owner_user_id = uuid.UUID(owner.get("/api/v1/auth/me").json()["user"]["id"])
    outreach = OutreachDraft(
        user_id=owner_user_id,
        person_name="Owner Person",
        target_text="Pasted profile text about the person.",
        goal="Say hello.",
        notes=[
            {"angle": "shared_context", "text": "We both write about design."},
            {"angle": "specific_compliment", "text": "Your last post was clear."},
            {"angle": "direct_ask", "text": "Could we talk for ten minutes?"},
        ],
        follow_ups=[
            {"step": 1, "text": "Thanks for connecting."},
            {"step": 2, "text": "Share one specific thought."},
            {"step": 3, "text": "Close the loop politely."},
        ],
        generation_metadata={"generated_by": "test"},
    )
    db.add(outreach)
    db.commit()
    db.refresh(outreach)

    intruder, intruder_headers = login(
        app, fake_linkedin, sub="matrix-intruder", email="matrix-intruder@example.test"
    )
    return {
        "owner": owner,
        "owner_headers": owner_headers,
        "intruder": intruder,
        "intruder_headers": intruder_headers,
        "ids": {
            "connection_id": connection["id"],
            "import_id": imported["id"],
            "tag_id": tag["id"],
            "job_id": job["id"],
            "artifact_id": artifact["id"],
            "outreach_id": str(outreach.id),
        },
    }


@pytest.mark.parametrize(("method", "path", "body"), CASES)
def test_another_members_row_is_always_404(
    matrix: dict[str, Any],
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    client: TestClient = matrix["intruder"]
    headers: dict[str, str] = matrix["intruder_headers"]
    url = path.format(**matrix["ids"])

    kwargs: dict[str, Any] = {"headers": headers}
    if body is not None:
        kwargs["json"] = body
    response = getattr(client, method.lower())(url, **kwargs)

    assert response.status_code == 404, (method, url, response.text)
    assert response.json()["title"] == "not_found"


def test_every_tenant_route_has_a_matrix_case(app: Any) -> None:
    # OpenAPI is the stable route inventory; walking `app.routes` is
    # FastAPI-version specific (routes may be wrapped in `_IncludedRouter`).
    spec = app.openapi()
    found: set[tuple[str, str]] = set()
    for path, methods in spec["paths"].items():
        params = set(re.findall(r"\{([^}]+)\}", path))
        for method in methods:
            if method.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            if params & TENANT_PARAMS:
                found.add((method.upper(), path))

    expected = {(method, path) for method, path, _body in CASES}
    assert found == expected


def test_lists_are_scoped_to_the_caller(matrix: dict[str, Any]) -> None:
    intruder: TestClient = matrix["intruder"]

    assert intruder.get("/api/v1/connections").json()["items"] == []
    assert intruder.get("/api/v1/imports").json() == []
    assert intruder.get("/api/v1/tags").json() == []
    assert intruder.get("/api/v1/outreach").json()["items"] == []


def test_another_members_tag_cannot_be_attached(
    matrix: dict[str, Any],
) -> None:
    intruder: TestClient = matrix["intruder"]
    headers: dict[str, str] = matrix["intruder_headers"]

    imported = import_rows(intruder, headers, "Bob,Bee,,,Beta,Designer,12 Mar 2021")
    assert imported["imported_count"] == 1
    own_connection = first_connection(intruder)

    response = intruder.put(
        f"/api/v1/connections/{own_connection['id']}/tags",
        json={"tag_ids": [matrix["ids"]["tag_id"]]},
        headers=headers,
    )
    assert response.status_code == 404
    assert intruder.get(f"/api/v1/connections/{own_connection['id']}").json()["tags"] == []


def test_a_failed_cross_tenant_delete_changes_nothing(matrix: dict[str, Any]) -> None:
    owner: TestClient = matrix["owner"]
    intruder: TestClient = matrix["intruder"]

    response = intruder.delete(
        f"/api/v1/connections/{matrix['ids']['connection_id']}",
        headers=matrix["intruder_headers"],
    )
    assert response.status_code == 404

    assert owner.get(f"/api/v1/connections/{matrix['ids']['connection_id']}").status_code == 200
    assert len(owner.get("/api/v1/connections").json()["items"]) == 1


def test_reordering_another_members_jobs_changes_nothing(matrix: dict[str, Any]) -> None:
    owner: TestClient = matrix["owner"]
    owner_headers: dict[str, str] = matrix["owner_headers"]
    intruder: TestClient = matrix["intruder"]
    intruder_headers: dict[str, str] = matrix["intruder_headers"]

    second = owner.post(
        "/api/v1/jobs",
        json={"role_title": "Second Role", "company": "Second Co"},
        headers=owner_headers,
    ).json()

    def orders() -> dict[str, int]:
        items = owner.get("/api/v1/jobs").json()["items"]
        return {item["id"]: item["sort_order"] for item in items}

    before = orders()
    response = intruder.post(
        "/api/v1/jobs/reorder",
        json=[second["id"], matrix["ids"]["job_id"]],
        headers=intruder_headers,
    )
    assert response.status_code == 204
    assert orders() == before


def test_import_rejects_a_file_that_is_not_csv(matrix: dict[str, Any]) -> None:
    intruder: TestClient = matrix["intruder"]
    response = upload(
        intruder,
        matrix["intruder_headers"],
        csv_body("Jane,Doe,,,Acme,,"),
        filename="connections.txt",
    )
    assert response.status_code == 415
    assert response.json()["title"] == "invalid_file_type"


def test_unknown_connection_id_is_404(matrix: dict[str, Any]) -> None:
    intruder: TestClient = matrix["intruder"]
    response = intruder.get(f"/api/v1/connections/{uuid.uuid4()}")
    assert response.status_code == 404
