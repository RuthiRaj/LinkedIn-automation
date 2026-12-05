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
from app.core.sessions import create_session
from app.db.models.network import Connection, ConnectionNote, ConnectionTag, Import, Tag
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

        db.commit()

        _session, token = create_session(db, user, settings)
        db.commit()

        print(
            json.dumps(
                {
                    "token": token,
                    "user_id": str(user.id),
                    "connections": ids,
                }
            )
        )


if __name__ == "__main__":
    main()
