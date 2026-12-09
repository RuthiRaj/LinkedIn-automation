"""Job Tracker service layer.

Phase 3: Kanban states, profile-based generation, explicit gaps for missing skills,
artifact versioning.
"""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.models.job import Job, JobArtifact, UserProfile
from app.errors import AppError
from app.schemas.job import JobCreate, JobPatch, UserProfileCreate
from app.services.ai import scan_for_key_leaks
from app.services.claims import JobFacts, ProfileFacts, find_job_claims
from app.services.prompts import build_prompt
from app.services.provider import LLMProvider, call_model

if TYPE_CHECKING:
    from app.db.models.user import User

#: Provider failures that degrade to the safe template path. A rejected draft
#: (unsupported claim) is deliberately *not* here: it surfaces as an error.
AI_FALLBACK_CODES = frozenset(
    {
        "ai_disabled",
        "ai_key_missing",
        "ai_timeout",
        "ai_rate_limited",
        "ai_quota_exceeded",
        "ai_auth_failed",
        "ai_unavailable",
        "ai_bad_response",
    }
)

MAX_GENERATION_ATTEMPTS = 2

ARTIFACT_TASKS = {
    "cover_letter": (
        "Write a cover letter body of three short paragraphs addressed to the hiring "
        "team. Use only facts from <profile>. Name the role and company. Do not add a "
        "salutation block, address, or signature beyond 'Sincerely,'."
    ),
    "resume_bullets": (
        "Write four to six resume bullet points for this role. Each bullet starts with "
        "a strong verb and describes work the member actually did, using only facts "
        "from <profile>. Do not include headings or commentary."
    ),
    "interview_prep": (
        "Write a concise interview preparation guide with headings for company "
        "research, questions to prepare, and questions to ask. Do not assert that the "
        "member has any skill that <profile> does not list."
    ),
}

AI_OUTPUT_REJECTED = (
    "The AI draft made claims your profile does not support, so it was not saved. "
    "Add the missing detail to your profile, or try again."
)


def _extract_skills_from_jd(jd_text: str) -> list[str]:
    """Extract skills from job description (simple keyword matching for Phase 3).

    Phase 4 will replace this with AI extraction.
    """
    # Common tech skill keywords to look for
    skill_keywords = [
        "python",
        "javascript",
        "typescript",
        "java",
        "go",
        "rust",
        "c++",
        "c#",
        "react",
        "vue",
        "angular",
        "svelte",
        "next.js",
        "nuxt",
        "remix",
        "django",
        "flask",
        "fastapi",
        "spring",
        "express",
        "nestjs",
        "postgresql",
        "mysql",
        "mongodb",
        "redis",
        "elasticsearch",
        "docker",
        "kubernetes",
        "aws",
        "gcp",
        "azure",
        "terraform",
        "git",
        "ci/cd",
        "github actions",
        "gitlab",
        "jenkins",
        "graphql",
        "rest",
        "grpc",
        "websockets",
        "machine learning",
        "ml",
        "ai",
        "llm",
        "pytorch",
        "tensorflow",
        "data analysis",
        "pandas",
        "numpy",
        "sql",
        "agile",
        "scrum",
        "kanban",
        "jira",
    ]
    jd_lower = jd_text.lower()
    found = [skill for skill in skill_keywords if skill in jd_lower]
    return found


def _extract_seniority(jd_text: str) -> str:
    """Extract seniority level from JD."""
    jd_lower = jd_text.lower()
    if any(kw in jd_lower for kw in ["principal", "staff", "lead", "architect"]):
        return "staff"
    if any(kw in jd_lower for kw in ["senior", "sr."]):
        return "senior"
    if any(kw in jd_lower for kw in ["junior", "jr.", "entry", "graduate"]):
        return "junior"
    return "mid"


def _extract_years(jd_text: str) -> int | None:
    """Extract years of experience from JD."""
    import re

    # Look for patterns like "5+ years", "3-5 years", "minimum 2 years"
    patterns = [
        r"(\d+)\+?\s*years?",
        r"minimum\s+(\d+)\s*years?",
        r"at least\s+(\d+)\s*years?",
        r"(\d+)\s*-\s*\d+\s*years?",
    ]
    for pattern in patterns:
        match = re.search(pattern, jd_text.lower())
        if match:
            return int(match.group(1))
    return None


def _extract_comp_hints(jd_text: str) -> list[str]:
    """Extract compensation hints from JD."""
    import re

    hints = []
    # Look for salary ranges, equity, benefits
    patterns = [
        (r"\$[\d,]+(?:\s*-\s*\$[\d,]+)?", "salary_range"),
        (r"equity", "equity"),
        (r"stock options?", "stock_options"),
        (r"bonus", "bonus"),
        (r"401k|pension", "retirement"),
        (r"health|dental|vision", "health_benefits"),
    ]
    jd_lower = jd_text.lower()
    for pattern, hint in patterns:
        if re.search(pattern, jd_lower):
            hints.append(hint)
    return hints


def _extract_keywords(jd_text: str) -> list[str]:
    """Extract important keywords from JD."""
    # Simple TF-IDF-like extraction (Phase 3 uses basic approach)
    import re

    words = re.findall(r"\b[a-zA-Z]{3,}\b", jd_text.lower())
    # Filter common words
    stopwords = {
        "the",
        "and",
        "for",
        "you",
        "with",
        "will",
        "our",
        "your",
        "are",
        "can",
        "this",
        "that",
        "have",
        "has",
        "been",
        "from",
        "they",
        "what",
        "who",
        "when",
        "where",
        "why",
        "how",
        "all",
        "any",
        "but",
        "not",
        "its",
        "out",
        "day",
        "use",
        "get",
        "one",
        "two",
        "new",
        "old",
        "see",
        "way",
        "may",
        "say",
        "she",
        "her",
        "him",
        "his",
        "them",
        "then",
        "than",
        "now",
        "did",
        "man",
        "men",
    }
    freq: dict[str, int] = {}
    for w in words:
        if w not in stopwords and len(w) > 3:
            freq[w] = freq.get(w, 0) + 1
    # Return top 20
    return sorted(freq.keys(), key=lambda k: freq[k], reverse=True)[:20]


def _detect_gaps(profile_skills: list[str], required_skills: list[str]) -> list[str]:
    """Detect missing skills (gaps) between profile and job requirements."""
    profile_set = {s.lower() for s in profile_skills}
    required_set = {s.lower() for s in required_skills}
    missing = required_set - profile_set
    return sorted(missing)


def create_job(
    db: DbSession,
    user: User,
    payload: JobCreate,
    *,
    commit: bool = True,
) -> Job:
    """Create a new job application."""
    # Extract from JD if requested
    skills = []
    seniority = ""
    years = None
    comp_hints = []
    keywords = []
    if payload.extract and payload.jd_text:
        skills = _extract_skills_from_jd(payload.jd_text)
        seniority = _extract_seniority(payload.jd_text)
        years = _extract_years(payload.jd_text)
        comp_hints = _extract_comp_hints(payload.jd_text)
        keywords = _extract_keywords(payload.jd_text)

    job = Job(
        user_id=user.id,
        role_title=payload.role_title,
        company=payload.company,
        location=payload.location,
        employment_type=payload.employment_type,
        jd_text=payload.jd_text,
        status=payload.status,
        sort_order=0,
        skills=skills,
        seniority=seniority,
        years=years,
        comp_hints=comp_hints,
        keywords=keywords,
    )
    db.add(job)
    if commit:
        db.commit()
        db.refresh(job)
    return job


def get_job(
    db: DbSession,
    user: User,
    job_id: uuid.UUID,
) -> Job | None:
    """Get a job by ID (tenant-scoped)."""
    return db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))


def list_jobs(
    db: DbSession,
    user: User,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Job]:
    """List jobs for a user, optionally filtered by status."""
    stmt = select(Job).where(Job.user_id == user.id)
    if status:
        stmt = stmt.where(Job.status == status)
    stmt = stmt.order_by(Job.sort_order, Job.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))


def update_job(
    db: DbSession,
    user: User,
    job_id: uuid.UUID,
    payload: JobPatch,
    *,
    commit: bool = True,
) -> Job:
    """Update a job."""
    job = get_job(db, user, job_id)
    if not job:
        raise AppError(404, "not_found", "Job not found")

    if payload.role_title is not None:
        job.role_title = payload.role_title
    if payload.company is not None:
        job.company = payload.company
    if payload.location is not None:
        job.location = payload.location
    if payload.employment_type is not None:
        job.employment_type = payload.employment_type
    if payload.jd_text is not None:
        job.jd_text = payload.jd_text
        # Re-extract if JD changed or explicit extract flag
        should_extract = payload.extract is True or (payload.extract is None and job.jd_text)
        if should_extract:
            job.skills = _extract_skills_from_jd(job.jd_text) if job.jd_text else []
            job.seniority = _extract_seniority(job.jd_text) if job.jd_text else ""
            job.years = _extract_years(job.jd_text) if job.jd_text else None
            job.comp_hints = _extract_comp_hints(job.jd_text) if job.jd_text else []
            job.keywords = _extract_keywords(job.jd_text) if job.jd_text else []
    if payload.status is not None:
        job.status = payload.status
    if payload.sort_order is not None:
        job.sort_order = payload.sort_order

    if commit:
        db.commit()
        db.refresh(job)
    return job


def delete_job(
    db: DbSession,
    user: User,
    job_id: uuid.UUID,
    *,
    commit: bool = True,
) -> bool:
    """Delete a job."""
    job = get_job(db, user, job_id)
    if not job:
        return False
    db.delete(job)
    if commit:
        db.commit()
    return True


def reorder_jobs(
    db: DbSession,
    user: User,
    job_ids: list[uuid.UUID],
    *,
    commit: bool = True,
) -> None:
    """Reorder jobs by sort_order."""
    for idx, job_id in enumerate(job_ids):
        job = get_job(db, user, job_id)
        if job:
            job.sort_order = idx
    if commit:
        db.commit()


def generate_artifact(
    db: DbSession,
    user: User,
    job_id: uuid.UUID,
    kind: str,
    profile: UserProfile | None = None,
    *,
    commit: bool = True,
    settings: Settings | None = None,
    box: SecretBox | None = None,
    provider: LLMProvider | None = None,
) -> JobArtifact:
    """Generate a draft for a job.

    With AI enabled and a stored profile, the draft comes from the configured
    provider and is claim-validated before storage. A provider failure (or a
    missing key) falls back to the template path so the feature degrades without
    inventing. An unsupported claim is an error, never a silent save.
    """
    job = get_job(db, user, job_id)
    if not job:
        raise AppError(404, "not_found", "Job not found")

    if kind not in ARTIFACT_TASKS:
        raise AppError(400, "invalid_kind", "Invalid artifact kind")

    # Use provided profile or fall back to user's default profile
    if profile is None:
        profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))

    metadata: dict[str, Any] = {
        "profile_id": str(profile.id) if profile else None,
        "job_skills": job.skills,
        "profile_skills": profile.skills if profile else [],
        "generated_by": "template",
    }

    content: str | None = None
    if (
        settings is not None
        and settings.ai_enabled
        and profile is not None
        and _profile_has_facts(profile)
    ):
        try:
            content, ai_metadata = _generate_with_ai(
                db,
                user,
                job,
                profile,
                kind,
                settings,
                box,
                provider,
            )
        except AppError as exc:
            if exc.code not in AI_FALLBACK_CODES:
                raise
            metadata["ai_fallback"] = exc.code
        else:
            metadata.update(ai_metadata)

    if content is None:
        if kind == "resume_bullets":
            content, _ = _generate_resume_bullets(job, profile)
        elif kind == "cover_letter":
            content, _ = _generate_cover_letter(job, profile)
        else:
            content, _ = _generate_interview_prep(job, profile)

    gaps = _detect_gaps(profile.skills if profile else [], job.skills)

    # Check for key leaks in generated content
    leaks = scan_for_key_leaks(content)
    if leaks:
        raise AppError(
            400, "key_leak_detected", "Generated content contains potential API key patterns"
        )

    latest_artifact = db.scalar(
        select(JobArtifact)
        .where(JobArtifact.job_id == job_id, JobArtifact.kind == kind)
        .order_by(JobArtifact.version.desc())
    )
    version = latest_artifact.version + 1 if latest_artifact else 1

    artifact = JobArtifact(
        job_id=job.id,
        user_id=user.id,
        kind=kind,
        content=content,
        gaps=gaps,
        version=version,
        generation_metadata=metadata,
    )
    db.add(artifact)
    if commit:
        db.commit()
        db.refresh(artifact)
    return artifact


def _profile_has_facts(profile: UserProfile | None) -> bool:
    if profile is None:
        return False
    return bool(profile.summary.strip() or profile.skills or profile.experience)


def _profile_payload(profile: UserProfile) -> dict[str, Any]:
    return {
        "summary": profile.summary,
        "skills": profile.skills or [],
        "experience": profile.experience or [],
        "education": profile.education or [],
        "achievements": profile.achievements or [],
    }


def _generate_with_ai(
    db: DbSession,
    user: User,
    job: Job,
    profile: UserProfile,
    kind: str,
    settings: Settings,
    box: SecretBox | None,
    provider: LLMProvider | None,
) -> tuple[str, dict[str, Any]]:
    """Call the provider, validate the claims, and retry once on a violation."""
    if box is None:
        raise AppError(503, "ai_disabled", "AI drafting is not configured.")

    job_facts = JobFacts.from_job(job)
    profile_facts = ProfileFacts.from_profile(profile)
    check_gap_skills = kind != "interview_prep"

    task = ARTIFACT_TASKS[kind]
    violations: list[str] = []
    model = settings.model_fast if kind == "interview_prep" else settings.model_quality

    for attempt in range(1, MAX_GENERATION_ATTEMPTS + 1):
        repair = ""
        if violations:
            repair = (
                "\n\nYour previous draft included claims the profile does not support: "
                + ", ".join(sorted(set(violations)))
                + ". Remove them completely and rewrite."
            )
        system, prompt = build_prompt(
            instructions=(
                "You write job-application drafts. The member profile is the only "
                "source of facts about the member."
            ),
            blocks=[
                ("job_description", f"{job.role_title} at {job.company}\n{job.jd_text}"),
                ("profile", json.dumps(_profile_payload(profile), ensure_ascii=False)),
            ],
            task=task + repair,
        )
        completion = call_model(
            db,
            user,
            box,
            settings,
            feature=f"job:{kind}",
            system=system,
            prompt=prompt,
            model=model,
            max_tokens=settings.ai_max_output_tokens,
            provider_override=provider,
        )
        if scan_for_key_leaks(completion.text):
            raise AppError(502, "ai_output_rejected", AI_OUTPUT_REJECTED)

        claims = find_job_claims(
            completion.text,
            profile=profile_facts,
            job=job_facts,
            check_gap_skills=check_gap_skills,
        )
        if not claims:
            return completion.text, {
                "generated_by": "ai",
                "model": completion.model,
                "provider": settings.ai_provider,
                "attempts": attempt,
                "claims_validated": True,
            }
        violations = [f"{claim.kind}: {claim.value}" for claim in claims]

    raise AppError(502, "ai_output_rejected", AI_OUTPUT_REJECTED)


def _generate_resume_bullets(job: Job, profile: UserProfile | None) -> tuple[str, list[str]]:
    """Generate resume bullets template."""
    gaps = _detect_gaps(profile.skills if profile else [], job.skills)

    lines = [
        f"## Resume Bullets for {job.role_title} at {job.company}",
        "",
        "### Key Qualifications",
        "",
    ]

    if profile:
        if profile.summary:
            lines.append(profile.summary)
            lines.append("")

        if profile.skills:
            matching = [s for s in profile.skills if s.lower() in {sk.lower() for sk in job.skills}]
            if matching:
                lines.append("**Matching Skills:** " + ", ".join(matching))
                lines.append("")

        if profile.experience:
            lines.append("### Relevant Experience")
            for exp in profile.experience[:3]:
                role = exp.get("role", "Role")
                company = exp.get("company", "Company")
                duration = exp.get("duration", "")
                lines.append(f"- **{role}** at {company} ({duration})")
                if exp.get("highlights"):
                    for h in exp["highlights"][:2]:
                        lines.append(f"  - {h}")
            lines.append("")

    lines.append("*Generated from template. Replace with your actual experience.*")

    return "\n".join(lines), gaps


def _generate_cover_letter(job: Job, profile: UserProfile | None) -> tuple[str, list[str]]:
    """Generate cover letter template."""
    gaps = _detect_gaps(profile.skills if profile else [], job.skills)

    lines = [
        f"## Cover Letter for {job.role_title} at {job.company}",
        "",
        "Dear Hiring Team,",
        "",
        f"I am writing to express my interest in the {job.role_title} position at {job.company}.",
        "",
    ]

    if profile and profile.summary:
        lines.append(profile.summary)
        lines.append("")

    if profile and profile.skills:
        matching = [s for s in profile.skills if s.lower() in {sk.lower() for sk in job.skills}]
        if matching:
            matching_str = ", ".join(matching[:5])
            lines.append(
                f"My background includes experience with {matching_str}, "
                "which align well with your requirements."
            )
            lines.append("")

    lines.extend(
        [
            "I would welcome the opportunity to discuss how my experience "
            "can contribute to your team.",
            "",
            "Sincerely,",
            "[Your Name]",
            "",
            "*Generated from template. Personalize before sending.*",
        ]
    )

    return "\n".join(lines), gaps


def _generate_interview_prep(job: Job, profile: UserProfile | None) -> tuple[str, list[str]]:
    """Generate interview preparation guide."""
    gaps = _detect_gaps(profile.skills if profile else [], job.skills)

    lines = [
        f"## Interview Preparation Guide: {job.role_title} at {job.company}",
        "",
        "### Company Research",
        "- Research the company mission, values, and recent news",
        "- Understand the team structure and product offerings",
        "",
        "### Technical Questions to Prepare",
        "- System design fundamentals",
        "- Coding problems (arrays, strings, trees, graphs)",
        "- Database queries and optimization",
        "",
    ]

    if job.skills:
        lines.append("### Skills to Review")
        for skill in job.skills[:10]:
            lines.append(f"- {skill}")
        lines.append("")

    lines.extend(
        [
            "### Behavioral Questions",
            "- Tell me about yourself",
            "- Why do you want to work at this company?",
            "- Describe a challenging project you worked on",
            "- How do you handle disagreements with team members?",
            "",
            "### Questions to Ask the Interviewer",
            "- What does success look like in this role?",
            "- How does the team collaborate and communicate?",
            "- What are the biggest challenges facing this team?",
            "",
            "*Generated from template. Research the specific role and customize further.*",
        ]
    )

    return "\n".join(lines), gaps


def count_jobs(
    db: DbSession,
    user: User,
    status: str | None = None,
) -> int:
    """Count jobs for a user, optionally filtered by status."""
    stmt = select(func.count(Job.id)).where(Job.user_id == user.id)
    if status:
        stmt = stmt.where(Job.status == status)
    result = db.scalar(stmt)
    return result if result is not None else 0


def list_artifacts(
    db: DbSession,
    user: User,
    job_id: uuid.UUID,
) -> list[JobArtifact]:
    """List all artifacts for a job."""
    return list(
        db.scalars(
            select(JobArtifact)
            .where(JobArtifact.job_id == job_id, JobArtifact.user_id == user.id)
            .order_by(JobArtifact.created_at.desc())
        )
    )


def get_artifact(
    db: DbSession,
    user: User,
    artifact_id: uuid.UUID,
) -> JobArtifact | None:
    """Get an artifact by ID."""
    return db.scalar(
        select(JobArtifact).where(JobArtifact.id == artifact_id, JobArtifact.user_id == user.id)
    )


def get_or_create_profile(
    db: DbSession,
    user: User,
    *,
    commit: bool = True,
) -> UserProfile:
    """Get or create the user's default profile."""
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if not profile:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        if commit:
            db.commit()
            db.refresh(profile)
    return profile


def update_profile(
    db: DbSession,
    user: User,
    payload: UserProfileCreate,
    *,
    commit: bool = True,
) -> UserProfile:
    """Update the user's profile."""
    profile = get_or_create_profile(db, user, commit=False)

    if payload.summary is not None:
        profile.summary = payload.summary
    if payload.skills is not None:
        profile.skills = payload.skills
    if payload.experience is not None:
        profile.experience = payload.experience
    if payload.education is not None:
        profile.education = payload.education
    if payload.achievements is not None:
        profile.achievements = payload.achievements
    if payload.linkedin_url is not None:
        profile.linkedin_url = payload.linkedin_url
    if payload.portfolio_url is not None:
        profile.portfolio_url = payload.portfolio_url

    if commit:
        db.commit()
        db.refresh(profile)
    return profile
