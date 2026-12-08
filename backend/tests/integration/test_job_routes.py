"""Tests for Job Tracker routes (Phase 3)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import FakeLinkedIn
from tests.integration.test_auth_flow import complete_login


def login(
    app: Any,
    fake: FakeLinkedIn,
    *,
    sub: str = "job-sub-1",
    email: str = "job-1@example.test",
) -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    fake.sub = sub
    fake.email = email
    response = complete_login(client, fake)
    assert response.status_code == 302
    csrf = client.get("/api/v1/auth/me").json()["csrf_token"]
    return client, {"X-CSRF-Token": csrf}


class TestJobRoutes:
    """Tests for Job Tracker endpoints."""

    def test_create_job_requires_auth(self, app: Any) -> None:
        client = TestClient(app)
        response = client.post(
            "/api/v1/jobs",
            json={"role_title": "Engineer", "company": "Acme"},
        )
        assert response.status_code == 401

    def test_create_job(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/jobs",
            json={
                "role_title": "Software Engineer",
                "company": "Acme Corp",
                "location": "Remote",
                "employment_type": "full-time",
                "jd_text": "Python, React, AWS required.",
                "extract": True,
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["role_title"] == "Software Engineer"
        assert data["company"] == "Acme Corp"
        assert data["status"] == "saved"
        assert "python" in data["skills"]
        assert "react" in data["skills"]
        assert "aws" in data["skills"]

    def test_create_job_without_extract(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/jobs",
            json={
                "role_title": "Designer",
                "company": "Design Co",
                "extract": False,
            },
            headers=headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert data["skills"] == []

    def test_create_job_rejects_oversized_jd_text(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/jobs",
            json={
                "role_title": "Engineer",
                "company": "Acme",
                "jd_text": "a" * 50_001,
            },
            headers=headers,
        )
        assert response.status_code == 422

    def test_list_jobs(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Create a few jobs
        for i in range(3):
            client.post(
                "/api/v1/jobs",
                json={"role_title": f"Job {i}", "company": f"Company {i}"},
                headers=headers,
            )
        response = client.get("/api/v1/jobs", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3

    def test_list_jobs_filtered_by_status(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        client.post(
            "/api/v1/jobs",
            json={"role_title": "A", "company": "A", "status": "saved"},
            headers=headers,
        )
        client.post(
            "/api/v1/jobs",
            json={"role_title": "B", "company": "B", "status": "applied"},
            headers=headers,
        )
        response = client.get("/api/v1/jobs?status=applied", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["status"] == "applied"

    def test_get_job(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        create_resp = client.post(
            "/api/v1/jobs",
            json={"role_title": "Engineer", "company": "Acme"},
            headers=headers,
        )
        job_id = create_resp.json()["id"]
        response = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == job_id
        assert data["role_title"] == "Engineer"

    def test_get_job_404_for_other_user(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client1, headers1 = login(app, fake_linkedin, sub="job-user-a", email="a@test")
        client2, headers2 = login(app, fake_linkedin, sub="job-user-b", email="b@test")

        create_resp = client1.post(
            "/api/v1/jobs",
            json={"role_title": "Engineer", "company": "Acme"},
            headers=headers1,
        )
        job_id = create_resp.json()["id"]

        response = client2.get(f"/api/v1/jobs/{job_id}", headers=headers2)
        assert response.status_code == 404

    def test_patch_job(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        create_resp = client.post(
            "/api/v1/jobs",
            json={"role_title": "Engineer", "company": "Acme"},
            headers=headers,
        )
        job_id = create_resp.json()["id"]
        response = client.patch(
            f"/api/v1/jobs/{job_id}",
            json={"role_title": "Senior Engineer", "status": "applied"},
            headers=headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["role_title"] == "Senior Engineer"
        assert data["status"] == "applied"

    def test_patch_job_re_extracts_on_jd_change(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        create_resp = client.post(
            "/api/v1/jobs",
            json={
                "role_title": "Engineer",
                "company": "Acme",
                "jd_text": "Python only",
                "extract": True,
            },
            headers=headers,
        )
        job_id = create_resp.json()["id"]
        assert "python" in create_resp.json()["skills"]

        response = client.patch(
            f"/api/v1/jobs/{job_id}",
            json={"jd_text": "Now we need React and TypeScript", "extract": True},
            headers=headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "react" in data["skills"]
        assert "typescript" in data["skills"]

    def test_delete_job(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        create_resp = client.post(
            "/api/v1/jobs",
            json={"role_title": "Engineer", "company": "Acme"},
            headers=headers,
        )
        job_id = create_resp.json()["id"]
        response = client.delete(f"/api/v1/jobs/{job_id}", headers=headers)
        assert response.status_code == 204
        # Verify gone
        get_resp = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert get_resp.status_code == 404

    def test_kanban_ordering(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        """Jobs should be ordered by sort_order then created_at desc."""
        client, headers = login(app, fake_linkedin)
        # Create jobs - they get sort_order 0, 1, 2 by default
        j1 = client.post(
            "/api/v1/jobs", json={"role_title": "A", "company": "A"}, headers=headers
        ).json()
        j2 = client.post(
            "/api/v1/jobs", json={"role_title": "B", "company": "B"}, headers=headers
        ).json()
        j3 = client.post(
            "/api/v1/jobs", json={"role_title": "C", "company": "C"}, headers=headers
        ).json()

        # Update sort_order to reorder
        client.patch(f"/api/v1/jobs/{j1['id']}", json={"sort_order": 2}, headers=headers)
        client.patch(f"/api/v1/jobs/{j2['id']}", json={"sort_order": 0}, headers=headers)
        client.patch(f"/api/v1/jobs/{j3['id']}", json={"sort_order": 1}, headers=headers)

        response = client.get("/api/v1/jobs", headers=headers)
        data = response.json()
        ids = [j["id"] for j in data["items"]]
        # Order should be B (0), C (1), A (2)
        assert ids == [j2["id"], j3["id"], j1["id"]]

    def test_reorder_rejects_malformed_uuid(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/jobs/reorder", json=["not-a-uuid"], headers=headers
        )
        assert response.status_code == 422


class TestJobArtifactRoutes:
    """Tests for job artifact generation endpoints."""

    def test_generate_artifact_requires_auth(self, app: Any) -> None:
        client = TestClient(app)
        response = client.post(
            "/api/v1/jobs/some-id/artifacts", json={"type": "cover_letter", "profile_id": "some-id"}
        )
        assert response.status_code == 401

    def test_generate_cover_letter(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        # Create job
        job_resp = client.post(
            "/api/v1/jobs",
            json={
                "role_title": "Engineer",
                "company": "Acme",
                "jd_text": "Python, React, AWS required",
                "extract": True,
            },
            headers=headers,
        )
        job_id = job_resp.json()["id"]
        # Create profile
        profile_resp = client.post(
            "/api/v1/profile",
            json={"summary": "Full-stack dev", "skills": ["python", "react"]},
            headers=headers,
        )
        profile_id = profile_resp.json()["id"]
        # Generate artifact
        response = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["type"] == "cover_letter"
        assert data["job_id"] == job_id
        assert "Engineer" in data["content"]
        assert "Acme" in data["content"]
        assert data["version"] == 1
        assert "aws" in data["gaps_detected"]  # job needs aws, profile doesn't have it

    def test_generate_rejects_malformed_profile_id(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        response = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": "not-a-uuid"},
            headers=headers,
        )
        assert response.status_code == 422

    def test_generate_resume_bullets(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        profile_resp = client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        profile_id = profile_resp.json()["id"]

        response = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "resume_bullets", "profile_id": profile_id},
            headers=headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert data["type"] == "resume_bullets"
        assert data["version"] == 1

    def test_generate_interview_prep(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        profile_resp = client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        profile_id = profile_resp.json()["id"]

        response = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "interview_prep", "profile_id": profile_id},
            headers=headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert data["type"] == "interview_prep"

    def test_artifact_versioning(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        profile_resp = client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        profile_id = profile_resp.json()["id"]

        client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers,
        ).json()
        a2 = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers,
        ).json()
        assert a2["version"] == 2

    def test_list_artifacts(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        profile_resp = client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        profile_id = profile_resp.json()["id"]

        client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers,
        )
        client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "resume_bullets", "profile_id": profile_id},
            headers=headers,
        )

        response = client.get(f"/api/v1/jobs/{job_id}/artifacts", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2

    def test_artifact_tenant_isolation(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client1, headers1 = login(app, fake_linkedin, sub="artifact-a", email="a@test")
        client2, headers2 = login(app, fake_linkedin, sub="artifact-b", email="b@test")

        job_resp = client1.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers1
        )
        job_id = job_resp.json()["id"]
        profile_resp = client2.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers2
        )
        profile_id = profile_resp.json()["id"]

        response = client2.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers2,
        )
        assert response.status_code == 404


class TestProfileRoutes:
    """Tests for user profile endpoints."""

    def test_get_profile_requires_auth(self, app: Any) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/profile")
        assert response.status_code == 401

    def test_create_profile(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/profile",
            json={
                "summary": "Full-stack developer",
                "skills": ["python", "react", "aws"],
                "experience": [{"role": "Engineer", "company": "Acme", "duration": "2 years"}],
            },
            headers=headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["summary"] == "Full-stack developer"
        assert data["skills"] == ["python", "react", "aws"]
        assert len(data["experience"]) == 1

    def test_get_profile(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        response = client.get("/api/v1/profile", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["summary"] == "Dev"
        assert data["skills"] == ["python"]

    def test_update_profile(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client, headers = login(app, fake_linkedin)
        client.post(
            "/api/v1/profile", json={"summary": "Original", "skills": ["python"]}, headers=headers
        )
        response = client.patch(
            "/api/v1/profile",
            json={"summary": "Updated", "skills": ["python", "react"]},
            headers=headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["summary"] == "Updated"
        assert data["skills"] == ["python", "react"]

    def test_profile_rejects_oversized_summary(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/profile",
            json={"summary": "a" * 10_001},
            headers=headers,
        )
        assert response.status_code == 422

    def test_profile_rejects_oversized_skill(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/profile",
            json={"skills": ["a" * 101]},
            headers=headers,
        )
        assert response.status_code == 422

    def test_profile_rejects_too_many_skills(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        client, headers = login(app, fake_linkedin)
        response = client.post(
            "/api/v1/profile",
            json={"skills": ["python"] * 101},
            headers=headers,
        )
        assert response.status_code == 422

    def test_profile_isolation(self, app: Any, fake_linkedin: FakeLinkedIn) -> None:
        client1, headers1 = login(app, fake_linkedin, sub="profile-a", email="a@test")
        client2, headers2 = login(app, fake_linkedin, sub="profile-b", email="b@test")

        client1.post(
            "/api/v1/profile", json={"summary": "User A", "skills": ["python"]}, headers=headers1
        )
        response = client2.get("/api/v1/profile", headers=headers2)
        assert response.status_code == 200  # Gets default empty profile
        data = response.json()
        assert data["summary"] == ""  # Not User A's profile


class TestJobRateLimiting:
    """Tests that AI generation endpoint is rate limited (integration with rate limiter)."""

    def test_ai_generation_rate_limited_per_user(
        self, app: Any, fake_linkedin: FakeLinkedIn
    ) -> None:
        """AI generation has 10/min/user limit."""
        client, headers = login(app, fake_linkedin)
        job_resp = client.post(
            "/api/v1/jobs", json={"role_title": "Engineer", "company": "Acme"}, headers=headers
        )
        job_id = job_resp.json()["id"]
        profile_resp = client.post(
            "/api/v1/profile", json={"summary": "Dev", "skills": ["python"]}, headers=headers
        )
        profile_id = profile_resp.json()["id"]

        # First 10 should succeed
        for i in range(10):
            response = client.post(
                f"/api/v1/jobs/{job_id}/artifacts",
                json={"type": "cover_letter", "profile_id": profile_id},
                headers=headers,
            )
            assert response.status_code == 201, f"Request {i + 1} failed: {response.text}"

        # 11th should be rate limited
        response = client.post(
            f"/api/v1/jobs/{job_id}/artifacts",
            json={"type": "cover_letter", "profile_id": profile_id},
            headers=headers,
        )
        assert response.status_code == 429
        assert "Retry-After" in response.headers
