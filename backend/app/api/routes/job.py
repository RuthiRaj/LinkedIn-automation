"""Job Tracker routes.

Phase 3: Kanban states, profile-based generation, explicit gaps for missing skills,
artifact versioning.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from fastapi import APIRouter

from app.deps import (
    CsrfProtected,
    DbDep,
    LLMProviderDep,
    RateLimitAiGeneration,
    RateLimitAiGenerationHourly,
    RateLimitAiGenerationIp,
    SecretBoxDep,
    SettingsDep,
    UserDep,
)
from app.errors import AppError
from app.schemas.job import (
    JobArtifactGenerate,
    JobArtifactOut,
    JobCreate,
    JobDetailOut,
    JobOut,
    JobPatch,
    PaginatedArtifacts,
    PaginatedJobs,
    UserProfileCreate,
    UserProfileOut,
)

if TYPE_CHECKING:
    from app.db.models.job import Job, JobArtifact, UserProfile

from app.services.job import (
    count_jobs,
    create_job,
    delete_job,
    generate_artifact,
    get_artifact,
    get_job,
    get_or_create_profile,
    list_artifacts,
    list_jobs,
    reorder_jobs,
    update_job,
    update_profile,
)

# Job routes with /jobs prefix
router = APIRouter(prefix="/jobs", tags=["jobs"])


# Job CRUD
@router.post("", response_model=JobOut, status_code=201, dependencies=[CsrfProtected])
def create_job_route(
    payload: JobCreate,
    user: UserDep,
    db: DbDep,
) -> JobOut:
    job = create_job(db, user, payload)
    return _job_to_out(job)


@router.get("", response_model=PaginatedJobs)
def list_jobs_route(
    user: UserDep,
    db: DbDep,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> PaginatedJobs:
    jobs = list_jobs(db, user, status=status, limit=limit, offset=offset)
    # Get total count (excluding limit/offset)
    total = count_jobs(db, user, status=status)
    return PaginatedJobs(total=total, items=[_job_to_out(j) for j in jobs])


@router.get("/{job_id}", response_model=JobDetailOut)
def get_job_route(
    job_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> JobDetailOut:
    job = get_job(db, user, job_id)
    if not job:
        raise AppError(404, "not_found", "Job not found")

    artifacts = list_artifacts(db, user, job_id)
    return JobDetailOut(
        **_job_to_out(job).model_dump(),
        jd_text=job.jd_text,
        artifacts=[_artifact_to_out(a) for a in artifacts],
    )


@router.patch("/{job_id}", response_model=JobOut, dependencies=[CsrfProtected])
def update_job_route(
    job_id: uuid.UUID,
    payload: JobPatch,
    user: UserDep,
    db: DbDep,
) -> JobOut:
    job = update_job(db, user, job_id, payload)
    return _job_to_out(job)


@router.delete("/{job_id}", status_code=204, dependencies=[CsrfProtected])
def delete_job_route(
    job_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> None:
    deleted = delete_job(db, user, job_id)
    if not deleted:
        raise AppError(404, "not_found", "Job not found")


@router.post("/reorder", status_code=204, dependencies=[CsrfProtected])
def reorder_jobs_route(
    job_ids: list[uuid.UUID],
    user: UserDep,
    db: DbDep,
) -> None:
    """Reorder jobs (kanban drag-drop)."""
    reorder_jobs(db, user, job_ids)


# Artifacts
@router.post(
    "/{job_id}/artifacts",
    response_model=JobArtifactOut,
    status_code=201,
    dependencies=[
        CsrfProtected,
        RateLimitAiGeneration,
        RateLimitAiGenerationHourly,
        RateLimitAiGenerationIp,
    ],
)
def generate_artifact_route(
    job_id: uuid.UUID,
    payload: JobArtifactGenerate,
    user: UserDep,
    db: DbDep,
    settings: SettingsDep,
    box: SecretBoxDep,
    provider: LLMProviderDep,
) -> JobArtifactOut:
    # Validate job exists
    job = get_job(db, user, job_id)
    if not job:
        raise AppError(404, "not_found", "Job not found")

    # Get profile if specified
    profile = None
    if payload.profile_id:
        from app.db.models.job import UserProfile

        profile = db.get(UserProfile, payload.profile_id)
        if not profile or profile.user_id != user.id:
            raise AppError(404, "not_found", "Profile not found")

    artifact = generate_artifact(
        db,
        user,
        job_id,
        payload.kind,
        profile=profile,
        settings=settings,
        box=box,
        provider=provider,
    )
    return _artifact_to_out(artifact)


@router.get("/{job_id}/artifacts", response_model=PaginatedArtifacts)
def list_artifacts_route(
    job_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> PaginatedArtifacts:
    # Validate job exists (tenant isolation check)
    job = get_job(db, user, job_id)
    if not job:
        raise AppError(404, "not_found", "Job not found")

    artifacts = list_artifacts(db, user, job_id)
    return PaginatedArtifacts(total=len(artifacts), items=[_artifact_to_out(a) for a in artifacts])


@router.get("/artifacts/{artifact_id}", response_model=JobArtifactOut)
def get_artifact_route(
    artifact_id: uuid.UUID,
    user: UserDep,
    db: DbDep,
) -> JobArtifactOut:
    artifact = get_artifact(db, user, artifact_id)
    if not artifact:
        raise AppError(404, "not_found", "Artifact not found")
    return _artifact_to_out(artifact)


# Profile routes with /profile prefix
profile_router = APIRouter(prefix="/profile", tags=["profile"])


@profile_router.post(
    "", response_model=UserProfileOut, status_code=201, dependencies=[CsrfProtected]
)
def create_profile_route(
    payload: UserProfileCreate,
    user: UserDep,
    db: DbDep,
) -> UserProfileOut:
    """Create user profile."""
    profile = update_profile(db, user, payload)
    return _profile_to_out(profile)


@profile_router.get("", response_model=UserProfileOut)
def get_profile_route(
    user: UserDep,
    db: DbDep,
) -> UserProfileOut:
    profile = get_or_create_profile(db, user)
    return _profile_to_out(profile)


@profile_router.patch("", response_model=UserProfileOut, dependencies=[CsrfProtected])
def update_profile_route(
    payload: UserProfileCreate,
    user: UserDep,
    db: DbDep,
) -> UserProfileOut:
    profile = update_profile(db, user, payload)
    return _profile_to_out(profile)


# Helpers
def _job_to_out(job: Job) -> JobOut:
    return JobOut(
        id=str(job.id),
        role_title=job.role_title,
        company=job.company,
        location=job.location,
        employment_type=job.employment_type,
        status=job.status,
        sort_order=job.sort_order,
        skills=job.skills or [],
        seniority=job.seniority or "",
        years=job.years,
        comp_hints=job.comp_hints or [],
        keywords=job.keywords or [],
        created_at=job.created_at.isoformat(),
        updated_at=job.updated_at.isoformat(),
    )


def _artifact_to_out(artifact: JobArtifact) -> JobArtifactOut:
    return JobArtifactOut(
        id=str(artifact.id),
        job_id=str(artifact.job_id),
        kind=artifact.kind,
        type=artifact.kind,  # Alias for kind (for JSON serialization)
        content=artifact.content,
        gaps=artifact.gaps or [],
        gaps_detected=artifact.gaps or [],  # Same as gaps for Phase 3
        generation_metadata=artifact.generation_metadata or {},
        version=artifact.version,
        created_at=artifact.created_at.isoformat(),
    )


def _profile_to_out(profile: UserProfile) -> UserProfileOut:
    return UserProfileOut(
        id=str(profile.id),
        summary=profile.summary,
        skills=profile.skills,
        experience=profile.experience,
        education=profile.education,
        achievements=profile.achievements,
        linkedin_url=profile.linkedin_url,
        portfolio_url=profile.portfolio_url,
        created_at=profile.created_at.isoformat(),
        updated_at=profile.updated_at.isoformat(),
    )
