"""Account upsert and credential storage.

Separated from the route so it can be tested without HTTP.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.core.crypto import SecretBox
from app.core.sessions import now
from app.db.models.user import OAuthCredential, User
from app.errors import AppError
from app.services.linkedin_oauth import LinkedInProfile, LinkedInToken, token_expiry
from app.services.tenancy import scoped


def upsert_linkedin_user(db: DbSession, profile: LinkedInProfile, *, commit: bool = True) -> User:
    """Create or refresh the member row.

    `commit=False` lets the caller fold the user, credential and session into a
    single transaction, so a failure halfway cannot leave a member with no
    credential and a spent authorization code.
    """
    user = db.scalar(select(User).where(User.linkedin_sub == profile.sub))
    created = user is None
    if user is None:
        user = User(kind="linkedin", linkedin_sub=profile.sub)
        db.add(user)

    user.name = profile.name or _fallback_name(profile)
    user.given_name = profile.given_name
    user.family_name = profile.family_name
    user.picture_url = profile.picture
    user.locale = profile.locale_tag
    user.last_login_at = now()

    # Only claim an address LinkedIn says it verified. An unverified one would
    # occupy the UNIQUE slot and could block the real owner forever. Identity is
    # keyed on `sub`, so an absent email costs nothing.
    if profile.email and profile.email_verified:
        owner = db.scalar(select(User).where(User.email == profile.email))
        if owner is None or owner is user:
            user.email = profile.email
            user.email_verified = True

    if not commit:
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            return _resolve_conflict(db, profile, created, exc)
        return user

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        return _resolve_conflict(db, profile, created, exc)

    db.refresh(user)
    return user


def _resolve_conflict(
    db: DbSession, profile: LinkedInProfile, created: bool, exc: IntegrityError
) -> User:
    if not created:
        raise AppError(
            409, "account_conflict", "This account could not be updated. Try again."
        ) from exc
    # Concurrent first login: the other request won the insert.
    existing = db.scalar(select(User).where(User.linkedin_sub == profile.sub))
    if existing is None:
        raise AppError(
            409, "account_conflict", "This account could not be created. Try again."
        ) from exc
    return existing


def store_linkedin_credential(
    db: DbSession,
    user: User,
    token: LinkedInToken,
    box: SecretBox,
    *,
    commit: bool = True,
) -> OAuthCredential:
    credential = db.scalar(
        scoped(OAuthCredential, user).where(OAuthCredential.provider == "linkedin")
    )
    if credential is None:
        credential = OAuthCredential(user_id=user.id, provider="linkedin")
        db.add(credential)

    credential.access_token_enc = box.encrypt(token.access_token)
    credential.scopes = token.scope
    credential.token_expires_at = token_expiry(token)
    credential.last_refreshed_at = datetime.now(UTC)

    if not commit:
        db.flush()
        return credential

    db.commit()
    db.refresh(credential)
    return credential


def linkedin_connected(db: DbSession, user: User) -> bool:
    return (
        db.scalar(scoped(OAuthCredential, user).where(OAuthCredential.provider == "linkedin"))
        is not None
    )


def _fallback_name(profile: LinkedInProfile) -> str:
    parts = [profile.given_name or "", profile.family_name or ""]
    joined = " ".join(part for part in parts if part).strip()
    return joined or "LinkedIn member"
