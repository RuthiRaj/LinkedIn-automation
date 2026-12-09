"""Outreach Drafter service.

The model gets the pasted person text, the member's stored profile, and the
goal. It must return exactly three connection notes with distinct angles and a
three-step follow-up. Every note is length-checked, checked for near-duplicates,
and claim-checked against the pasted text plus the profile before it is stored.
"""

from __future__ import annotations

import json
import re
import uuid
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.config import Settings
from app.core.crypto import SecretBox
from app.db.models.job import UserProfile
from app.db.models.outreach import OutreachDraft
from app.errors import AppError
from app.schemas.outreach import MAX_NOTE_CHARS, OutreachCreate, OutreachFollowUp, OutreachNote
from app.services.claims import ProfileFacts, find_outreach_claims
from app.services.prompts import build_prompt
from app.services.provider import ERROR_MESSAGES, LLMProvider, call_model

if TYPE_CHECKING:
    from app.db.models.user import User

ANGLES = ("shared_context", "specific_compliment", "direct_ask")
MAX_ATTEMPTS = 2
SIMILARITY_LIMIT = 0.8

REJECTED = (
    "The AI response did not meet the outreach rules (three distinct notes, each "
    "under 300 characters, facts only from your profile and the pasted text). "
    "Nothing was saved. Try again."
)

TASK = (
    "Return strict JSON only, with this exact shape:\n"
    '{"notes": [{"angle": "shared_context", "text": "..."}, '
    '{"angle": "specific_compliment", "text": "..."}, '
    '{"angle": "direct_ask", "text": "..."}], '
    '"follow_ups": [{"step": 1, "text": "..."}, {"step": 2, "text": "..."}, '
    '{"step": 3, "text": "..."}]}\n\n'
    "Rules:\n"
    "- Exactly three connection notes, one for each angle, in that order.\n"
    f"- Each note MUST be at most {MAX_NOTE_CHARS} characters. Count carefully.\n"
    "- The three notes must be clearly different in wording and approach.\n"
    "- Use only facts that appear in <person_profile> or <profile>. Invent nothing.\n"
    "- The direct_ask note asks for a short conversation; it never promises a sale.\n"
    "- Exactly three follow-up steps, each short and ready for a human to edit.\n"
    "- Do not include a subject line, commentary, or markdown fences."
)


def _strip_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _parse_payload(text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(_strip_fences(text))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.casefold())


def _similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _normalise(left), _normalise(right)).ratio()


def _validate(
    data: dict[str, Any],
    *,
    allowed_text: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    problems: list[str] = []
    raw_notes = data.get("notes")
    raw_follow_ups = data.get("follow_ups")

    notes: list[dict[str, Any]] = []
    if not isinstance(raw_notes, list) or len(raw_notes) != 3:
        problems.append("notes must be a list of exactly three items")
    else:
        seen_angles: list[str] = []
        for item in raw_notes:
            if not isinstance(item, dict):
                problems.append("each note must be an object with angle and text")
                continue
            angle = item.get("angle")
            text = item.get("text")
            if angle not in ANGLES:
                problems.append("each note needs one of the three required angles")
                continue
            if not isinstance(text, str) or not text.strip():
                problems.append("each note needs non-empty text")
                continue
            stripped = text.strip()
            if len(stripped) > MAX_NOTE_CHARS:
                problems.append(f"note for {angle} is longer than {MAX_NOTE_CHARS} characters")
            seen_angles.append(angle)
            notes.append({"angle": angle, "text": stripped})
        if sorted(seen_angles) != sorted(ANGLES):
            problems.append("the three angles must each appear exactly once")
        for index, left in enumerate(notes):
            for right in notes[index + 1 :]:
                if _similarity(left["text"], right["text"]) >= SIMILARITY_LIMIT:
                    problems.append("notes are too similar to each other")

    follow_ups: list[dict[str, Any]] = []
    if not isinstance(raw_follow_ups, list) or len(raw_follow_ups) != 3:
        problems.append("follow_ups must be a list of exactly three items")
    else:
        for item in raw_follow_ups:
            if not isinstance(item, dict):
                problems.append("each follow-up must be an object with step and text")
                continue
            step = item.get("step")
            text = item.get("text")
            if step not in {1, 2, 3}:
                problems.append("each follow-up needs a step from 1 to 3")
                continue
            if not isinstance(text, str) or not text.strip():
                problems.append("each follow-up needs non-empty text")
                continue
            follow_ups.append({"step": step, "text": text.strip()})
        if sorted(item["step"] for item in follow_ups) != [1, 2, 3]:
            problems.append("the three follow-up steps must each appear exactly once")

    if notes and not problems:
        claims = find_outreach_claims(
            "\n".join(note["text"] for note in notes),
            allowed_text=allowed_text,
        )
        for claim in claims:
            problems.append(f"unsupported {claim.kind}: {claim.value}")

    return notes, follow_ups, problems


def generate_outreach(
    db: DbSession,
    user: User,
    payload: OutreachCreate,
    *,
    settings: Settings,
    box: SecretBox | None,
    provider: LLMProvider | None = None,
    commit: bool = True,
) -> OutreachDraft:
    """Generate, validate and persist one outreach draft."""
    if not settings.ai_enabled:
        raise AppError(503, "ai_disabled", ERROR_MESSAGES["ai_disabled"])
    if box is None:
        raise AppError(503, "ai_disabled", ERROR_MESSAGES["ai_disabled"])

    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    profile_facts = ProfileFacts.from_profile(profile)
    profile_payload = {
        "summary": profile.summary if profile else "",
        "skills": profile.skills if profile else [],
        "experience": profile.experience if profile else [],
        "achievements": profile.achievements if profile else [],
    }
    person_block = payload.target_text
    if payload.person_name:
        person_block = f"Name: {payload.person_name}\n{payload.target_text}"
    allowed_text = f"{profile_facts.blob}\n{payload.target_text}\n{payload.person_name}"

    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        repair = ""
        if problems:
            repair = (
                "\n\nYour previous answer broke these rules: "
                + "; ".join(sorted(set(problems)))
                + ". Rewrite it and satisfy every rule."
            )
        system, prompt = build_prompt(
            instructions=(
                "You write short LinkedIn connection notes and a follow-up sequence "
                "for a human to copy, edit, and send themselves."
            ),
            blocks=[
                ("person_profile", person_block),
                ("profile", json.dumps(profile_payload, ensure_ascii=False)),
                ("goal", payload.goal),
            ],
            task=TASK + repair,
        )
        completion = call_model(
            db,
            user,
            box,
            settings,
            feature="outreach_draft",
            system=system,
            prompt=prompt,
            model=settings.model_quality,
            max_tokens=settings.ai_max_output_tokens,
            provider_override=provider,
        )
        data = _parse_payload(completion.text)
        if data is None:
            problems = ["the response was not valid JSON"]
            continue
        notes, follow_ups, problems = _validate(data, allowed_text=allowed_text)
        if not problems:
            validated_notes = [OutreachNote(**note) for note in notes]
            validated_follow_ups = [OutreachFollowUp(**item) for item in follow_ups]
            draft = OutreachDraft(
                user_id=user.id,
                person_name=payload.person_name,
                target_text=payload.target_text,
                goal=payload.goal,
                notes=[note.model_dump() for note in validated_notes],
                follow_ups=[item.model_dump() for item in validated_follow_ups],
                generation_metadata={
                    "generated_by": "ai",
                    "model": completion.model,
                    "provider": settings.ai_provider,
                    "attempts": attempt,
                    "claims_validated": True,
                },
            )
            db.add(draft)
            if commit:
                db.commit()
                db.refresh(draft)
            return draft

    raise AppError(502, "ai_output_rejected", REJECTED)


def list_outreach(
    db: DbSession,
    user: User,
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[OutreachDraft]:
    return list(
        db.scalars(
            select(OutreachDraft)
            .where(OutreachDraft.user_id == user.id)
            .order_by(OutreachDraft.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def count_outreach(db: DbSession, user: User) -> int:
    result = db.scalar(select(func.count(OutreachDraft.id)).where(OutreachDraft.user_id == user.id))
    return result if result is not None else 0


def get_outreach(
    db: DbSession,
    user: User,
    outreach_id: uuid.UUID,
) -> OutreachDraft | None:
    return db.scalar(
        select(OutreachDraft).where(
            OutreachDraft.id == outreach_id,
            OutreachDraft.user_id == user.id,
        )
    )


def delete_outreach(
    db: DbSession,
    user: User,
    outreach_id: uuid.UUID,
    *,
    commit: bool = True,
) -> bool:
    draft = get_outreach(db, user, outreach_id)
    if not draft:
        return False
    db.delete(draft)
    if commit:
        db.commit()
    return True
