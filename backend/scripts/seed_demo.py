"""Seed a fake demo tenant for local screenshots and manual UI checks.

Dev-only. Never run against a real database. Creates:
- one `demo` user ("Robin Demo") with a fresh session cookie value,
- one import record and thirteen fake connections with notes and tags,
- follow-up dates spread across this week, next 7 days and overdue.

Run from `backend/` with the same environment the server uses:

    python -m scripts.seed_demo

It prints one JSON object with the session token and a few connection ids.
The raw token is printed so Playwright can set the cookie; it is not stored.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta

from app.config import get_settings
from app.core.crypto import SecretBox
from app.core.sessions import create_session
from app.db.models.ai import AICredential, AIUsageEvent
from app.db.models.job import Job, JobArtifact, UserProfile
from app.db.models.network import Connection, ConnectionNote, ConnectionTag, Import, Tag
from app.db.models.outreach import OutreachDraft
from app.db.models.user import User
from app.db.session import create_engine_from_settings, create_session_factory

DEMO_SUB = "demo-screenshot-tenant"


def dedupe(first: str, last: str, company: str) -> str:
    key = "|".join(part.strip().casefold() for part in (first, last, company))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def main() -> None:
    settings = get_settings()
    if settings.environment != "dev":
        raise SystemExit("seed_demo only runs with ENVIRONMENT=dev")

    engine = create_engine_from_settings(settings)
    factory = create_session_factory(engine)
    today = datetime.now(UTC).date()

    with factory() as db:
        existing = db.query(User).filter(User.linkedin_sub == DEMO_SUB).one_or_none()
        if existing is not None:
            db.delete(existing)
            db.commit()

        user = User(
            kind="demo",
            linkedin_sub=DEMO_SUB,
            name="Robin Demo",
            given_name="Robin",
            family_name="Demo",
            timezone="UTC",
        )
        db.add(user)
        db.flush()

        record = Import(
            user_id=user.id,
            filename="Connections.csv",
            byte_size=48_213,
            total_rows=14,
            imported_count=13,
            duplicate_count=1,
            skipped_count=0,
            error_summary={"errors": [], "warning_count": 2},
        )
        db.add(record)
        db.flush()

        tag_specs = {
            "Hiring": "#2563eb",
            "Alumni": "#7c3aed",
            "Design": "#db2777",
            "Investors": "#0891b2",
        }
        tags: dict[str, Tag] = {}
        for name, color in tag_specs.items():
            tag = Tag(user_id=user.id, name=name, name_normalized=name.casefold(), color=color)
            db.add(tag)
            tags[name] = tag
        db.flush()

        def day(offset: int) -> date:
            return today + timedelta(days=offset)

        specs: list[dict[str, object]] = [
            {
                "first": "Amara",
                "last": "Okafor",
                "company": "Northwind Studio",
                "position": "Product Designer",
                "connected": day(-300),
                "last_contacted": day(-15),
                "next_follow_up": today,
                "note": "Ask about the design systems role",
                "tags": ["Design", "Hiring"],
                "notes": [
                    "Met at Config 2025. Loved her talk on design tokens.",
                    "Sent the case study deck — she said she would review it this week.",
                ],
            },
            {
                "first": "Grace",
                "last": "Liu",
                "company": "Atlas Talent",
                "position": "Technical Recruiter",
                "connected": day(-220),
                "last_contacted": day(-4),
                "next_follow_up": day(-3),
                "note": "They asked for an updated portfolio",
                "tags": ["Hiring"],
                "notes": ["Intro call booked for next week."],
            },
            {
                "first": "Daniel",
                "last": "Reyes",
                "company": "Lumen Labs",
                "position": "Engineering Manager",
                "connected": day(-400),
                "last_contacted": day(-7),
                "next_follow_up": day(2),
                "note": None,
                "tags": ["Hiring"],
                "notes": ["Hiring two backend engineers."],
            },
            {
                "first": "Ravi",
                "last": "Menon",
                "company": "Orbit",
                "position": "Product Manager",
                "connected": day(-450),
                "last_contacted": day(-3),
                "next_follow_up": day(4),
                "note": "Intro to their platform team",
                "tags": ["Alumni"],
                "notes": ["Worked together at Meridian."],
            },
            {
                "first": "Hana",
                "last": "Sato",
                "company": "Kite",
                "position": "UX Researcher",
                "connected": day(-250),
                "last_contacted": day(-30),
                "next_follow_up": day(6),
                "note": None,
                "tags": ["Design", "Alumni"],
                "notes": [],
            },
            {
                "first": "Ethan",
                "last": "Brooks",
                "company": "Stackline",
                "position": "CTO",
                "connected": day(-900),
                "last_contacted": day(-80),
                "next_follow_up": day(-10),
                "note": None,
                "tags": ["Investors"],
                "notes": ["Angel investor, writes cheques around $25k."],
            },
            {
                "first": "Zoe",
                "last": "Carter",
                "company": "Fathom",
                "position": "Staff Engineer",
                "connected": day(-1000),
                "last_contacted": day(-5),
                "next_follow_up": day(1),
                "note": None,
                "tags": ["Hiring"],
                "notes": [],
            },
            {
                "first": "Priya",
                "last": "Natarajan",
                "company": "Fieldnote",
                "position": "Founder",
                "connected": day(-200),
                "last_contacted": None,
                "next_follow_up": None,
                "note": None,
                "tags": ["Investors"],
                "notes": [],
            },
            {
                "first": "Tomás",
                "last": "Ferreira",
                "company": "Helio",
                "position": "Data Scientist",
                "connected": day(-800),
                "last_contacted": day(-126),
                "next_follow_up": None,
                "note": None,
                "tags": [],
                "notes": [],
            },
            {
                "first": "Lucas",
                "last": "Meyer",
                "company": "Northstar",
                "position": "Account Executive",
                "connected": day(-150),
                "last_contacted": None,
                "next_follow_up": None,
                "note": None,
                "tags": [],
                "notes": [],
            },
            {
                "first": "Sofia",
                "last": "Almeida",
                "company": "Brightpath",
                "position": "Marketing Lead",
                "connected": day(-180),
                "last_contacted": day(-24),
                "next_follow_up": today,
                "note": None,
                "tags": [],
                "notes": [],
            },
            {
                "first": "Noah",
                "last": "Kim",
                "company": "Meridian",
                "position": "Backend Engineer",
                "connected": day(-500),
                "last_contacted": day(-56),
                "next_follow_up": day(5),
                "note": None,
                "tags": ["Alumni"],
                "notes": [],
            },
            {
                "first": "Iris",
                "last": "Novak",
                "company": "Beacon",
                "position": "Analyst",
                "connected": day(-700),
                "last_contacted": day(-400),
                "next_follow_up": None,
                "note": None,
                "tags": [],
                "notes": [],
                "status": "archived",
            },
        ]

        ids: dict[str, str] = {}
        for spec in specs:
            first = str(spec["first"])
            last = str(spec["last"])
            company = str(spec["company"])
            connection = Connection(
                user_id=user.id,
                import_id=record.id,
                first_name=first,
                last_name=last,
                company=company,
                position=str(spec["position"]),
                linkedin_url=f"https://www.linkedin.com/in/{first.lower()}-{last.lower()}-demo",
                connected_on=spec["connected"],  # type: ignore[arg-type]
                status=str(spec.get("status", "active")),
                last_contacted_on=spec["last_contacted"],  # type: ignore[arg-type]
                next_follow_up_on=spec["next_follow_up"],  # type: ignore[arg-type]
                follow_up_note=spec["note"],  # type: ignore[arg-type]
                dedupe_hash=dedupe(first, last, company),
            )
            db.add(connection)
            db.flush()
            ids[f"{first} {last}"] = str(connection.id)

            for tag_name in spec["tags"]:  # type: ignore[union-attr]
                db.add(
                    ConnectionTag(
                        connection_id=connection.id,
                        tag_id=tags[str(tag_name)].id,
                        user_id=user.id,
                    )
                )

            for index, body in enumerate(spec["notes"]):  # type: ignore[union-attr]
                db.add(
                    ConnectionNote(
                        user_id=user.id,
                        connection_id=connection.id,
                        body=str(body),
                        created_at=datetime.now(UTC) - timedelta(days=index + 1),
                    )
                )

        # --- Phase 3 demo data: profile, jobs, artifacts, AI usage -------------
        db.add(
            UserProfile(
                user_id=user.id,
                summary=(
                    "Product engineer who builds accessible, well-tested interfaces and the "
                    "design systems behind them."
                ),
                skills=["TypeScript", "React", "Accessibility", "Design systems", "PostgreSQL"],
                experience=[
                    {
                        "title": "Product Engineer",
                        "company": "Analytical Engines",
                        "dates": "2022 – present",
                        "highlights": [
                            "Rebuilt the component library on accessible primitives.",
                            "Cut the production bundle by 40%.",
                        ],
                    },
                    {
                        "title": "Frontend Engineer",
                        "company": "Meridian",
                        "dates": "2019 – 2022",
                        "highlights": ["Shipped the first design-token pipeline."],
                    },
                ],
                education=[
                    {
                        "institution": "State University",
                        "degree": "BSc Computer Science",
                        "dates": "2015 – 2019",
                    }
                ],
                achievements=["Spoke at Config about design tokens"],
                linkedin_url="https://www.linkedin.com/in/robin-demo",
                portfolio_url="https://robin.example.test",
            )
        )
        db.flush()

        job_specs: list[dict[str, object]] = [
            {
                "role_title": "Senior Product Engineer",
                "company": "Northwind Studio",
                "location": "Remote",
                "employment_type": "Full-time",
                "status": "saved",
                "skills": ["TypeScript", "React", "Design systems"],
                "seniority": "senior",
                "years": 5,
                "comp_hints": ["$150k–$180k"],
                "keywords": ["accessibility", "design tokens"],
                "jd_text": (
                    "Northwind Studio is hiring a senior product engineer to own our design "
                    "system. You will build accessible TypeScript and React components, "
                    "partner with designers, and raise the bar for quality."
                ),
            },
            {
                "role_title": "Staff Frontend Engineer",
                "company": "Lumen Labs",
                "location": "Berlin",
                "employment_type": "Full-time",
                "status": "applied",
                "skills": ["TypeScript", "React", "GraphQL"],
                "seniority": "staff",
                "years": 7,
                "comp_hints": ["€95k–€120k"],
                "keywords": ["platform", "developer experience"],
                "jd_text": (
                    "We need a staff frontend engineer to lead our web platform, improve "
                    "developer experience, and mentor engineers across the org."
                ),
                "artifacts": [
                    {
                        "kind": "cover_letter",
                        "version": 1,
                        "content": (
                            "Dear Lumen Labs team,\n\nI build accessible TypeScript and React "
                            "interfaces and the design systems that keep them consistent. At "
                            "Analytical Engines I rebuilt our component library on accessible "
                            "primitives and cut the production bundle by 40%."
                        ),
                        "gaps": ["Kubernetes (requested, not in your profile)"],
                    },
                    {
                        "kind": "cover_letter",
                        "version": 2,
                        "content": (
                            "Dear Lumen Labs team,\n\nI would like to lead your web platform. My "
                            "work centres on accessible TypeScript and React, with a track record "
                            "of rebuilding component libraries and reducing bundle size."
                        ),
                        "gaps": ["Kubernetes (requested, not in your profile)"],
                    },
                    {
                        "kind": "resume_bullets",
                        "version": 1,
                        "content": (
                            "- Rebuilt the component library on accessible primitives "
                            "(TypeScript, React).\n"
                            "- Cut the production bundle by 40%.\n"
                            "- Shipped the first design-token pipeline at Meridian."
                        ),
                        "gaps": [],
                    },
                ],
            },
            {
                "role_title": "Design Systems Lead",
                "company": "Kite",
                "location": "Remote",
                "employment_type": "Full-time",
                "status": "interview",
                "skills": ["Design systems", "Figma", "React"],
                "seniority": "lead",
                "years": 6,
                "comp_hints": [],
                "keywords": ["tokens", "documentation"],
                "jd_text": "Lead our design systems practice across web and mobile.",
            },
            {
                "role_title": "Principal Engineer",
                "company": "Orbit",
                "location": "London",
                "employment_type": "Full-time",
                "status": "offer",
                "skills": ["Architecture", "TypeScript"],
                "seniority": "principal",
                "years": 10,
                "comp_hints": ["£120k+"],
                "keywords": ["architecture"],
                "jd_text": "Set technical direction for our platform group.",
            },
            {
                "role_title": "Engineering Manager",
                "company": "Stackline",
                "location": "Remote",
                "employment_type": "Full-time",
                "status": "rejected",
                "skills": ["Leadership", "Hiring"],
                "seniority": "manager",
                "years": 8,
                "comp_hints": [],
                "keywords": ["people"],
                "jd_text": "Manage a team of eight engineers.",
            },
        ]

        job_ids: dict[str, str] = {}
        for order, spec in enumerate(job_specs):
            job = Job(
                user_id=user.id,
                role_title=str(spec["role_title"]),
                company=str(spec["company"]),
                location=str(spec["location"]),
                employment_type=str(spec["employment_type"]),
                status=str(spec["status"]),
                jd_text=str(spec["jd_text"]),
                skills=spec["skills"],  # type: ignore[arg-type]
                seniority=str(spec["seniority"]),
                years=spec["years"],  # type: ignore[arg-type]
                comp_hints=spec["comp_hints"],  # type: ignore[arg-type]
                keywords=spec["keywords"],  # type: ignore[arg-type]
                sort_order=order,
            )
            db.add(job)
            db.flush()
            job_ids[str(spec["role_title"])] = str(job.id)

            for artifact_spec in spec.get("artifacts", []):  # type: ignore[union-attr]
                db.add(
                    JobArtifact(
                        user_id=user.id,
                        job_id=job.id,
                        kind=str(artifact_spec["kind"]),
                        content=str(artifact_spec["content"]),
                        gaps=list(artifact_spec["gaps"]),  # type: ignore[arg-type]
                        version=int(artifact_spec["version"]),
                        generation_metadata={"source": "demo", "provider": "none"},
                    )
                )

        # --- Phase 4A demo data: one outreach draft (fake, no provider call) ---
        db.add(
            OutreachDraft(
                user_id=user.id,
                person_name="Amara Okafor",
                target_text=(
                    "Amara leads design at Northwind Studio. She writes about design "
                    "systems and mentors new designers."
                ),
                goal="Ask about her design systems work and whether her team is hiring.",
                notes=[
                    {
                        "angle": "shared_context",
                        "text": (
                            "We both care about design systems that stay consistent as teams grow."
                        ),
                    },
                    {
                        "angle": "specific_compliment",
                        "text": ("Your writing on mentoring new designers was clear and generous."),
                    },
                    {
                        "angle": "direct_ask",
                        "text": (
                            "Would you have ten minutes to talk about your design systems work?"
                        ),
                    },
                ],
                follow_ups=[
                    {"step": 1, "text": "Thanks for connecting. No ask yet."},
                    {
                        "step": 2,
                        "text": "Share one specific thought about her recent post.",
                    },
                    {
                        "step": 3,
                        "text": "Close the loop politely if there is no reply.",
                    },
                ],
                generation_metadata={
                    "generated_by": "ai",
                    "provider": "demo",
                    "attempts": 1,
                    "claims_validated": True,
                },
            )
        )

        # A saved (fake) provider key so Settings shows the masked hint.
        demo_key = "demo" + "-provider" + "-key" + "-1234"
        box = SecretBox(get_settings().fernet_keys)
        db.add(
            AICredential(
                user_id=user.id,
                api_key_enc=box.encrypt(demo_key),
                key_hint=demo_key[-4:],
            )
        )

        for index, feature in enumerate(("cover_letter", "resume_bullets", "interview_prep")):
            db.add(
                AIUsageEvent(
                    user_id=user.id,
                    provider="openai",
                    feature=feature,
                    model="gpt-4o-mini",
                    input_tokens=600 + index * 120,
                    output_tokens=240 + index * 40,
                    latency_ms=900 + index * 250,
                    status="success",
                    created_at=datetime.now(UTC) - timedelta(hours=index + 1),
                )
            )

        db.commit()

        _session, token = create_session(db, user, settings)
        db.commit()

        print(
            json.dumps(
                {
                    "token": token,
                    "user_id": str(user.id),
                    "connections": ids,
                    "jobs": job_ids,
                }
            )
        )


if __name__ == "__main__":
    main()
