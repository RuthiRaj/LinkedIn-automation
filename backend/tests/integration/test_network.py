from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.network import Connection, ConnectionNote, ConnectionTag, Tag
from tests.conftest import FakeLinkedIn
from tests.integration.test_auth_flow import complete_login

HEADER = "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"


def login(
    app: Any,
    fake: FakeLinkedIn,
    *,
    sub: str = "network-sub-a",
    email: str = "network-a@example.test",
) -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    fake.sub = sub
    fake.email = email
    response = complete_login(client, fake)
    assert response.status_code == 302
    csrf = client.get("/api/v1/auth/me").json()["csrf_token"]
    return client, {"X-CSRF-Token": csrf}


def csv_body(*rows: str) -> bytes:
    return (HEADER + "".join(f"{row}\n" for row in rows)).encode()


def upload(
    client: TestClient,
    headers: dict[str, str],
    body: bytes,
    *,
    filename: str = "Connections.csv",
    content_type: str = "text/csv",
) -> Any:
    return client.post(
        "/api/v1/connections/import",
        files={"file": (filename, body, content_type)},
        headers=headers,
    )


def import_rows(client: TestClient, headers: dict[str, str], *rows: str) -> dict[str, Any]:
    response = upload(client, headers, csv_body(*rows))
    assert response.status_code == 201, response.text
    payload: dict[str, Any] = response.json()
    return payload


def first_connection(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/v1/connections", params=params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    assert items
    return items[0]


def test_import_returns_counts_and_persists_rows(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    payload = import_rows(
        client,
        headers,
        "Jane,Doe,https://www.linkedin.com/in/jane,,Acme,Engineer,12 Mar 2021",
        "John,Roe,,,Globex,Designer,2020-01-02",
        "Jane,Doe,https://www.linkedin.com/in/jane,,Acme,Engineer,12 Mar 2021",
        ",,,,Acme,,",
    )

    assert payload["total_rows"] == 4
    assert payload["imported_count"] == 2
    assert payload["duplicate_count"] == 1
    assert payload["skipped_count"] == 1
    assert payload["errors"][0]["reason"] == "missing_name"
    # The summary must not echo any raw field value.
    assert "Jane" not in str(payload)

    listing = client.get("/api/v1/connections").json()["items"]
    assert {item["first_name"] for item in listing} == {"Jane", "John"}
    assert client.get("/api/v1/imports").json()[0]["imported_count"] == 2


def test_reuploading_the_same_file_is_a_no_op(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    body = csv_body("Jane,Doe,,,Acme,Engineer,12 Mar 2021")

    first = upload(client, headers, body)
    second = upload(client, headers, body)

    assert first.json()["imported_count"] == 1
    assert second.json()["imported_count"] == 0
    assert second.json()["duplicate_count"] == 1
    assert len(client.get("/api/v1/connections").json()["items"]) == 1


def test_list_filters_by_query_and_tag(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(
        client,
        headers,
        "Jane,Doe,,,Acme,Engineer,12 Mar 2021",
        "John,Roe,,,Globex,Designer,12 Mar 2021",
    )

    assert len(client.get("/api/v1/connections?q=globex").json()["items"]) == 1

    tag = client.post("/api/v1/tags", json={"name": "Recruiter"}, headers=headers).json()
    jane = first_connection(client, q="jane")
    response = client.put(
        f"/api/v1/connections/{jane['id']}/tags",
        json={"tag_ids": [tag["id"]]},
        headers=headers,
    )
    assert response.status_code == 200

    tagged = client.get("/api/v1/connections?tag=RECRUITER").json()["items"]
    assert [item["first_name"] for item in tagged] == ["Jane"]
    assert tagged[0]["tags"][0]["name"] == "Recruiter"


def test_cursor_pagination_returns_each_row_once(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(
        client,
        headers,
        "Aaron,Alpha,,,Acme,,12 Mar 2021",
        "Bob,Beta,,,Acme,,12 Mar 2021",
        "Cara,Gamma,,,Acme,,12 Mar 2021",
    )

    first = client.get("/api/v1/connections?limit=2&sort=name").json()
    assert len(first["items"]) == 2
    assert first["next_cursor"]

    second = client.get(
        "/api/v1/connections",
        params={"limit": 2, "sort": "name", "cursor": first["next_cursor"]},
    ).json()
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None

    ids = [item["id"] for item in first["items"] + second["items"]]
    assert len(ids) == len(set(ids)) == 3

    bad = client.get("/api/v1/connections?cursor=not-a-cursor")
    assert bad.status_code == 400
    assert bad.json()["title"] == "invalid_cursor"


def test_patch_updates_follow_up_fields_and_archive(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(client, headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(client)

    response = client.patch(
        f"/api/v1/connections/{connection['id']}",
        json={
            "status": "archived",
            "last_contacted_on": "2026-01-01",
            "next_follow_up_on": "2026-02-01",
            "follow_up_note": "  send the intro  ",
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "archived"
    assert body["follow_up_note"] == "send the intro"
    assert body["last_contacted_on"] == "2026-01-01"

    assert client.get("/api/v1/connections").json()["items"] == []
    assert len(client.get("/api/v1/connections?status=archived").json()["items"]) == 1

    cleared = client.patch(
        f"/api/v1/connections/{connection['id']}",
        json={"follow_up_note": "   "},
        headers=headers,
    )
    assert cleared.json()["follow_up_note"] is None

    missing = client.patch(
        f"/api/v1/connections/{uuid.uuid4()}", json={"status": "active"}, headers=headers
    )
    assert missing.status_code == 404


def test_notes_are_append_only_and_trimmed(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(client, headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(client)
    path = f"/api/v1/connections/{connection['id']}/notes"

    created = client.post(path, json={"body": "  met at a conference  "}, headers=headers)
    assert created.status_code == 201
    assert created.json()["body"] == "met at a conference"

    notes = client.get(path).json()
    assert [note["body"] for note in notes] == ["met at a conference"]

    blank = client.post(path, json={"body": "   "}, headers=headers)
    assert blank.status_code == 422
    assert blank.json()["title"] == "invalid_note"


def test_delete_connection_removes_it(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(client, headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(client)

    assert (
        client.delete(f"/api/v1/connections/{connection['id']}", headers=headers).status_code == 204
    )
    assert client.get(f"/api/v1/connections/{connection['id']}").status_code == 404


def test_deleting_an_import_cascades_connections_notes_and_tag_links(
    app: Any, fake_linkedin: FakeLinkedIn, db: Session
) -> None:
    client, headers = login(app, fake_linkedin)
    imported = import_rows(
        client,
        headers,
        "Jane,Doe,,,Acme,Engineer,12 Mar 2021",
        "John,Roe,,,Globex,Designer,12 Mar 2021",
    )
    connection = first_connection(client, q="jane")
    tag = client.post("/api/v1/tags", json={"name": "Recruiter"}, headers=headers).json()

    client.post(
        f"/api/v1/connections/{connection['id']}/notes",
        json={"body": "keep in touch"},
        headers=headers,
    )
    client.put(
        f"/api/v1/connections/{connection['id']}/tags",
        json={"tag_ids": [tag["id"]]},
        headers=headers,
    )

    response = client.delete(f"/api/v1/imports/{imported['id']}", headers=headers)
    assert response.status_code == 204

    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Connection)) == 0
    assert db.scalar(select(func.count()).select_from(ConnectionNote)) == 0
    assert db.scalar(select(func.count()).select_from(ConnectionTag)) == 0
    # Tags are reusable and are not owned by an import.
    assert db.scalar(select(func.count()).select_from(Tag)) == 1
    assert client.get("/api/v1/imports").json() == []


def test_follow_up_reasons_are_derived_from_stored_data(
    app: Any, fake_linkedin: FakeLinkedIn
) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(
        client,
        headers,
        "Due,Due,,,Acme,,12 Mar 2021",
        "Over,Over,,,Acme,,12 Mar 2021",
        "Stale,Stale,,,Acme,,12 Mar 2021",
        "Never,Never,,,Acme,,12 Mar 2021",
        "Tagged,Tagged,,,Acme,,12 Mar 2021",
    )
    today = datetime.now(UTC).date()

    by_name = {
        item["first_name"]: item
        for item in client.get("/api/v1/connections?limit=50").json()["items"]
    }

    def patch(first_name: str, **fields: str) -> None:
        response = client.patch(
            f"/api/v1/connections/{by_name[first_name]['id']}",
            json=fields,
            headers=headers,
        )
        assert response.status_code == 200

    patch("Due", next_follow_up_on=today.isoformat())
    patch("Over", next_follow_up_on=(today - timedelta(days=3)).isoformat())
    patch("Stale", last_contacted_on=(today - timedelta(days=200)).isoformat())
    patch("Tagged", follow_up_note="intro to the design team")

    tag = client.post("/api/v1/tags", json={"name": "Recruiter"}, headers=headers).json()
    client.put(
        f"/api/v1/connections/{by_name['Tagged']['id']}/tags",
        json={"tag_ids": [tag["id"]]},
        headers=headers,
    )

    week = client.get("/api/v1/connections/follow-ups?window=this_week&limit=50").json()
    reasons = {
        item["connection"]["first_name"]: [reason["code"] for reason in item["reasons"]]
        for item in week["items"]
    }
    assert reasons["Due"][0] == "follow_up_due"
    assert reasons["Stale"][0] == "stale_contact"
    assert reasons["Never"] == ["never_contacted"]
    assert reasons["Tagged"] == ["never_contacted", "tagged", "note"]
    assert all(reasons.values())

    overdue = client.get("/api/v1/connections/follow-ups?window=overdue").json()
    over = next(item for item in overdue["items"] if item["connection"]["first_name"] == "Over")
    assert over["reasons"][0]["code"] == "follow_up_overdue"
    assert over["reasons"][0]["days"] == 3


def test_tag_crud_and_assignment(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(client, headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(client)

    created = client.post(
        "/api/v1/tags", json={"name": "Recruiter", "color": "#ff0000"}, headers=headers
    )
    assert created.status_code == 201
    tag = created.json()
    assert tag["color"] == "#ff0000"

    duplicate = client.post("/api/v1/tags", json={"name": "recruiter"}, headers=headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["title"] == "tag_exists"

    renamed = client.patch(
        f"/api/v1/tags/{tag['id']}",
        json={"name": "Hiring", "color": "#00ff00"},
        headers=headers,
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Hiring"

    other = client.post("/api/v1/tags", json={"name": "Other"}, headers=headers).json()
    conflict = client.patch(f"/api/v1/tags/{other['id']}", json={"name": "hiring"}, headers=headers)
    assert conflict.status_code == 409

    forged = client.put(
        f"/api/v1/connections/{connection['id']}/tags",
        json={"tag_ids": [str(uuid.uuid4())]},
        headers=headers,
    )
    assert forged.status_code == 404

    assigned = client.put(
        f"/api/v1/connections/{connection['id']}/tags",
        json={"tag_ids": [tag["id"], other["id"], tag["id"]]},
        headers=headers,
    )
    assert assigned.status_code == 200
    assert {item["name"] for item in assigned.json()} == {"Hiring", "Other"}

    replaced = client.put(
        f"/api/v1/connections/{connection['id']}/tags",
        json={"tag_ids": [other["id"]]},
        headers=headers,
    )
    assert [item["name"] for item in replaced.json()] == ["Other"]

    assert client.delete(f"/api/v1/tags/{other['id']}", headers=headers).status_code == 204
    detail = client.get(f"/api/v1/connections/{connection['id']}").json()
    assert detail["tags"] == []


def test_import_validation_through_http(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)

    wrong_type = upload(client, headers, b"a,b\n1,2\n", content_type="application/json")
    assert wrong_type.status_code == 415

    wrong_columns = upload(client, headers, b"Name,Company\nJane,Acme\n")
    assert wrong_columns.status_code == 422
    assert wrong_columns.json()["title"] == "invalid_csv"

    too_large = upload(client, headers, b"x" * (2_097_152 + 1))
    assert too_large.status_code == 413
    assert too_large.json()["title"] == "import_too_large"

    no_csrf = upload(client, {}, csv_body("Jane,Doe,,,Acme,,"))
    assert no_csrf.status_code == 403
    assert no_csrf.json()["title"] == "csrf_failed"


def test_mutations_require_csrf(app: Any, fake_linkedin: FakeLinkedIn) -> None:
    client, headers = login(app, fake_linkedin)
    import_rows(client, headers, "Jane,Doe,,,Acme,Engineer,12 Mar 2021")
    connection = first_connection(client)

    for method, path, body in (
        ("patch", f"/api/v1/connections/{connection['id']}", {"status": "archived"}),
        ("delete", f"/api/v1/connections/{connection['id']}", None),
        ("post", f"/api/v1/connections/{connection['id']}/notes", {"body": "x"}),
        ("put", f"/api/v1/connections/{connection['id']}/tags", {"tag_ids": []}),
        ("post", "/api/v1/tags", {"name": "X"}),
    ):
        kwargs: dict[str, Any] = {}
        if body is not None:
            kwargs["json"] = body
        response = getattr(client, method)(path, **kwargs)
        assert response.status_code == 403, (method, path, response.text)
