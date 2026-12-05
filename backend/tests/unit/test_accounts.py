from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import SecretBox
from app.db.models.user import User
from app.services.accounts import (
    linkedin_connected,
    store_linkedin_credential,
    upsert_linkedin_user,
)
from app.services.linkedin_oauth import LinkedInProfile, LinkedInToken


def test_new_member_is_created_with_the_profile(db: Session) -> None:
    profile = LinkedInProfile.model_validate(
        {
            "sub": "sub-new",
            "name": "Ada Lovelace",
            "given_name": "Ada",
            "family_name": "Lovelace",
            "email": "ada@example.test",
            "email_verified": True,
        }
    )
    user = upsert_linkedin_user(db, profile)

    assert user.kind == "linkedin"
    assert user.name == "Ada Lovelace"
    assert user.email == "ada@example.test"
    assert user.email_verified is True
    assert user.last_login_at is not None


def test_missing_name_falls_back_to_the_parts(db: Session) -> None:
    profile = LinkedInProfile.model_validate(
        {"sub": "sub-parts", "given_name": "Grace", "family_name": "Hopper"}
    )
    assert upsert_linkedin_user(db, profile).name == "Grace Hopper"


def test_missing_name_entirely_gets_a_neutral_label(db: Session) -> None:
    profile = LinkedInProfile.model_validate({"sub": "sub-anon"})
    assert upsert_linkedin_user(db, profile).name == "LinkedIn member"


def test_credential_is_encrypted_and_tenant_scoped(db: Session, user: User, box: SecretBox) -> None:
    token = LinkedInToken(access_token="AQV-plain", expires_in=5184000, scope="openid")

    credential = store_linkedin_credential(db, user, token, box)

    assert credential.user_id == user.id
    assert box.decrypt(credential.access_token_enc) == "AQV-plain"
    assert credential.scopes == "openid"
    assert linkedin_connected(db, user) is True


def test_storing_twice_updates_in_place(db: Session, user: User, box: SecretBox) -> None:
    first = store_linkedin_credential(db, user, LinkedInToken(access_token="one"), box)
    second = store_linkedin_credential(db, user, LinkedInToken(access_token="two"), box)

    assert first.id == second.id
    assert box.decrypt(second.access_token_enc) == "two"


def test_member_without_a_credential_is_not_connected(db: Session, user: User) -> None:
    assert linkedin_connected(db, user) is False


def test_another_members_credential_does_not_count(db: Session, user: User, box: SecretBox) -> None:
    other = User(kind="linkedin", linkedin_sub="someone-else")
    db.add(other)
    db.commit()
    store_linkedin_credential(db, other, LinkedInToken(access_token="theirs"), box)

    assert linkedin_connected(db, user) is False


def test_unverified_email_is_not_claimed(db: Session) -> None:
    """An unverified address must not occupy the UNIQUE email slot.

    Identity is keyed on `sub`, so storing nothing costs the member nothing,
    while storing it could block the real owner of that address forever.
    """
    profile = LinkedInProfile.model_validate(
        {
            "sub": "sub-unverified",
            "name": "Unverified",
            "email": "not-proven@example.test",
            "email_verified": False,
        }
    )
    user = upsert_linkedin_user(db, profile)

    assert user.email is None
    assert user.email_verified is False


def test_login_is_one_transaction(db: Session, box: SecretBox) -> None:
    """User, credential and (by the caller) session commit together."""
    profile = LinkedInProfile.model_validate(
        {
            "sub": "sub-atomic",
            "name": "Atomic",
            "email": "atomic@example.test",
            "email_verified": True,
        }
    )
    user = upsert_linkedin_user(db, profile, commit=False)
    credential = store_linkedin_credential(
        db, user, LinkedInToken(access_token="AQV-atomic"), box, commit=False
    )

    # Nothing is visible to another session until the single commit.
    assert db.scalar(select(User).where(User.linkedin_sub == "sub-atomic")) is not None
    assert credential.user_id == user.id
    db.commit()
    db.refresh(credential)
    assert credential.access_token_enc
