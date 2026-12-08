"""Tests for Job Tracker service (Phase 3)."""

from __future__ import annotations

import re

import pytest
from sqlalchemy.orm import Session

from app.db.models.job import Job, UserProfile
from app.db.models.user import User
from app.schemas.job import JobArtifactGenerate, JobCreate, JobPatch, UserProfileCreate
from app.services.job import (
    _detect_gaps,
    _extract_skills_from_jd,
    create_job,
    delete_job,
    generate_artifact,
    get_job,
    get_or_create_profile,
    list_jobs,
    update_job,
    update_profile,
)


class TestExtractSkillsFromJD:
    """Tests for skill extraction from job description."""

    def test_extracts_common_skills(self) -> None:
        jd = (
            "We need a Python developer with React and TypeScript experience. "
            "Docker and AWS required."
        )
        skills = _extract_skills_from_jd(jd)
        assert "python" in skills
        assert "react" in skills
        assert "typescript" in skills
        assert "docker" in skills
        assert "aws" in skills

    def test_returns_empty_for_no_matches(self) -> None:
        jd = "We need a developer with great communication skills."
        skills = _extract_skills_from_jd(jd)
        assert skills == []

    def test_case_insensitive(self) -> None:
        jd = "PYTHON and python and Python"
        skills = _extract_skills_from_jd(jd)
        assert skills == ["python"]

    def test_deduplicates(self) -> None:
        jd = "Python, python, PYTHON"
        skills = _extract_skills_from_jd(jd)
        assert skills.count("python") == 1


class TestDetectGaps:
    """Tests for gap detection."""

    def test_detects_missing_skills(self) -> None:
        profile_skills = ["python", "react"]
        required_skills = ["python", "react", "typescript", "aws"]
        gaps = _detect_gaps(profile_skills, required_skills)
        assert "typescript" in gaps
        assert "aws" in gaps
        assert "python" not in gaps

    def test_returns_empty_when_no_gaps(self) -> None:
        profile_skills = ["python", "react", "typescript"]
        required_skills = ["python", "react"]
        gaps = _detect_gaps(profile_skills, required_skills)
        assert gaps == []

    def test_case_insensitive(self) -> None:
        profile_skills = ["Python", "REACT"]
        required_skills = ["python", "react", "TypeScript"]
        gaps = _detect_gaps(profile_skills, required_skills)
        assert "typescript" in gaps


class TestJobCRUD:
    """Tests for Job CRUD operations."""

    @pytest.fixture
    def user(self, db: Session) -> User:
        created = User(
            kind="linkedin",
            linkedin_sub="job-sub-1",
            email="job-1@example.test",
            name="Test Member",
            email_verified=True,
        )
        db.add(created)
        db.commit()
        db.refresh(created)
        return created

    def test_create_job(self, db: Session, user: User) -> None:
        payload = JobCreate(
            role_title="Software Engineer",
            company="Acme Corp",
            location="Remote",
            employment_type="full-time",
            jd_text="Python, React required",
            extract=True,
        )
        job = create_job(db, user, payload)
        assert job.id is not None
        assert job.user_id == user.id
        assert job.role_title == "Software Engineer"
        assert job.company == "Acme Corp"
        assert job.status == "saved"
        assert "python" in job.skills
        assert "react" in job.skills

    def test_create_job_without_extract(self, db: Session, user: User) -> None:
        payload = JobCreate(
            role_title="Designer",
            company="Design Co",
            location="NYC",
            employment_type="contract",
            extract=False,
        )
        job = create_job(db, user, payload)
        assert job.skills == []

    def test_get_job(self, db: Session, user: User) -> None:
        payload = JobCreate(role_title="Engineer", company="Acme")
        created = create_job(db, user, payload)
        job = get_job(db, user, created.id)
        assert job is not None
        assert job.id == created.id

    def test_get_job_returns_none_for_other_user(self, db: Session, user: User) -> None:
        other = User(
            kind="linkedin",
            linkedin_sub="other-sub",
            email="other@test",
            name="Other",
            email_verified=True,
        )
        db.add(other)
        db.commit()

        payload = JobCreate(role_title="Engineer", company="Acme")
        created = create_job(db, user, payload)
        job = get_job(db, other, created.id)
        assert job is None

    def test_list_jobs(self, db: Session, user: User) -> None:
        create_job(db, user, JobCreate(role_title="Job 1", company="A"))
        create_job(db, user, JobCreate(role_title="Job 2", company="B", status="applied"))
        create_job(db, user, JobCreate(role_title="Job 3", company="C", status="interview"))

        jobs = list_jobs(db, user)
        assert len(jobs) == 3

    def test_list_jobs_filtered_by_status(self, db: Session, user: User) -> None:
        create_job(db, user, JobCreate(role_title="Job 1", company="A", status="saved"))
        create_job(db, user, JobCreate(role_title="Job 2", company="B", status="applied"))
        create_job(db, user, JobCreate(role_title="Job 3", company="C", status="interview"))

        applied = list_jobs(db, user, status="applied")
        assert len(applied) == 1
        assert applied[0].status == "applied"

    def test_update_job(self, db: Session, user: User) -> None:
        created = create_job(db, user, JobCreate(role_title="Engineer", company="Acme"))
        payload = JobPatch(role_title="Senior Engineer", status="applied")
        updated = update_job(db, user, created.id, payload)
        assert updated.role_title == "Senior Engineer"
        assert updated.status == "applied"

    def test_update_job_re_extracts_on_jd_change(self, db: Session, user: User) -> None:
        created = create_job(
            db,
            user,
            JobCreate(role_title="Engineer", company="Acme", jd_text="Python only", extract=True),
        )
        assert "python" in created.skills

        payload = JobPatch(jd_text="Now we need React and TypeScript", extract=True)
        updated = update_job(db, user, created.id, payload)
        assert "react" in updated.skills
        assert "typescript" in updated.skills

    def test_delete_job(self, db: Session, user: User) -> None:
        created = create_job(db, user, JobCreate(role_title="Engineer", company="Acme"))
        result = delete_job(db, user, created.id)
        assert result is True
        assert get_job(db, user, created.id) is None

    def test_delete_job_returns_false_for_missing(self, db: Session, user: User) -> None:
        import uuid

        result = delete_job(db, user, uuid.uuid4())
        assert result is False


class TestArtifactGeneration:
    """Tests for artifact generation."""

    @pytest.fixture
    def user(self, db: Session) -> User:
        created = User(
            kind="linkedin",
            linkedin_sub="artifact-sub-1",
            email="artifact-1@example.test",
            name="Test Member",
            email_verified=True,
        )
        db.add(created)
        db.commit()
        db.refresh(created)
        return created

    @pytest.fixture
    def job(self, db: Session, user: User) -> Job:
        return create_job(
            db,
            user,
            JobCreate(
                role_title="Software Engineer",
                company="Acme Corp",
                location="Remote",
                employment_type="full-time",
                jd_text="We need Python, React, and AWS experience.",
                extract=True,
            ),
        )

    @pytest.fixture
    def profile(self, db: Session, user: User) -> UserProfile:
        from app.services.job import get_or_create_profile

        profile = get_or_create_profile(db, user)
        profile.summary = "Full-stack developer with 5 years experience."
        profile.skills = ["python", "react", "sql"]
        profile.experience = [
            {
                "role": "Senior Engineer",
                "company": "TechCo",
                "duration": "3 years",
                "highlights": ["Built APIs", "Led team"],
            }
        ]
        db.commit()
        db.refresh(profile)
        return profile

    def test_generate_cover_letter(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        payload = JobArtifactGenerate(kind="cover_letter", profile_id=str(profile.id))
        artifact = generate_artifact(db, user, job.id, payload.kind, profile=profile)
        assert artifact.kind == "cover_letter"
        assert "Software Engineer" in artifact.content
        assert "Acme Corp" in artifact.content
        assert "Full-stack developer" in artifact.content
        assert artifact.version == 1

    def test_generate_resume_bullets(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        payload = JobArtifactGenerate(kind="resume_bullets", profile_id=str(profile.id))
        artifact = generate_artifact(db, user, job.id, payload.kind, profile=profile)
        assert artifact.kind == "resume_bullets"
        assert artifact.version == 1

    def test_generate_interview_prep(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        payload = JobArtifactGenerate(kind="interview_prep", profile_id=str(profile.id))
        artifact = generate_artifact(db, user, job.id, payload.kind, profile=profile)
        assert artifact.kind == "interview_prep"
        assert artifact.version == 1

    def test_artifact_versioning(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        payload = JobArtifactGenerate(kind="cover_letter", profile_id=str(profile.id))
        generate_artifact(db, user, job.id, payload.kind, profile=profile)
        a2 = generate_artifact(db, user, job.id, payload.kind, profile=profile)
        assert a2.version == 2

    def test_gap_detection_in_artifact(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        # Profile has python, react but job needs python, react, aws
        payload = JobArtifactGenerate(kind="cover_letter", profile_id=str(profile.id))
        artifact = generate_artifact(db, user, job.id, payload.kind, profile=profile)
        assert "aws" in artifact.gaps

    def test_gap_skill_never_appears_in_cover_letter_or_bullets(
        self, db: Session, user: User, job: Job, profile: UserProfile
    ) -> None:
        # The profile lacks aws; it may appear only in the separate gaps list,
        # never in the generated prose as experience or learning.
        cover = generate_artifact(db, user, job.id, "cover_letter", profile=profile)
        assert "aws" in cover.gaps
        assert re.search(r"\baws\b", cover.content.lower()) is None

        bullets = generate_artifact(db, user, job.id, "resume_bullets", profile=profile)
        assert "aws" in bullets.gaps
        assert re.search(r"\baws\b", bullets.content.lower()) is None

    def test_artifact_tenant_isolation(self, db: Session, user: User, job: Job) -> None:
        other = User(
            kind="linkedin",
            linkedin_sub="other-artifact",
            email="other-artifact@test",
            name="Other",
            email_verified=True,
        )
        db.add(other)
        db.commit()

        from app.errors import AppError
        from app.services.job import get_or_create_profile

        profile = get_or_create_profile(db, other)
        db.commit()

        payload = JobArtifactGenerate(kind="cover_letter", profile_id=str(profile.id))
        with pytest.raises(AppError) as exc:
            generate_artifact(db, other, job.id, payload.kind)
        assert exc.value.status_code == 404


class TestProfileManagement:
    """Tests for user profile CRUD."""

    @pytest.fixture
    def user(self, db: Session) -> User:
        created = User(
            kind="linkedin",
            linkedin_sub="profile-sub-1",
            email="profile-1@example.test",
            name="Test Member",
            email_verified=True,
        )
        db.add(created)
        db.commit()
        db.refresh(created)
        return created

    def test_get_or_create_profile(self, db: Session, user: User) -> None:
        profile = get_or_create_profile(db, user)
        assert profile.user_id == user.id
        # Second call returns same
        profile2 = get_or_create_profile(db, user)
        assert profile2.id == profile.id

    def test_update_profile(self, db: Session, user: User) -> None:
        payload = UserProfileCreate(
            summary="Experienced developer",
            skills=["python", "react", "aws"],
            experience=[{"role": "Engineer", "company": "Acme", "duration": "2 years"}],
        )
        profile = update_profile(db, user, payload)
        assert profile.summary == "Experienced developer"
        assert profile.skills == ["python", "react", "aws"]
        assert len(profile.experience) == 1

    def test_update_profile_partial(self, db: Session, user: User) -> None:
        # First set some data
        update_profile(db, user, UserProfileCreate(summary="Original", skills=["python"]))
        # Then partial update
        profile = update_profile(db, user, UserProfileCreate(skills=["python", "react"]))
        assert profile.summary == "Original"
        assert profile.skills == ["python", "react"]
