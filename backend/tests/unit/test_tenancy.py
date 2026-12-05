from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import Session

from app.db.models.user import OAuthCredential, User
from app.errors import AppError
from app.services.tenancy import get_or_404, scoped


def test_scoped_filters_to_the_owner(db: Session, user: User) -> None:
    other = User(kind="linkedin", linkedin_sub="someone-else")
    db.add(other)
    db.commit()

    db.add(OAuthCredential(user_id=user.id, provider="linkedin", access_token_enc=b"a"))
    db.add(OAuthCredential(user_id=other.id, provider="linkedin", access_token_enc=b"b"))
    db.commit()

    mine = db.scalars(scoped(OAuthCredential, user)).all()
    assert len(mine) == 1
    assert mine[0].user_id == user.id


def test_scoped_refuses_a_model_without_a_tenant_column(db: Session, user: User) -> None:
    with pytest.raises(TypeError, match="not tenant-owned"):
        scoped(User, user)


def test_get_or_404_returns_the_entity(db: Session, user: User) -> None:
    credential = OAuthCredential(user_id=user.id, provider="linkedin", access_token_enc=b"a")
    db.add(credential)
    db.commit()

    assert get_or_404(db, OAuthCredential, user, credential.id).id == credential.id


def test_get_or_404_hides_another_tenants_row(db: Session, user: User) -> None:
    other = User(kind="linkedin", linkedin_sub="someone-else")
    db.add(other)
    db.commit()
    theirs = OAuthCredential(user_id=other.id, provider="linkedin", access_token_enc=b"b")
    db.add(theirs)
    db.commit()

    with pytest.raises(AppError) as raised:
        get_or_404(db, OAuthCredential, user, theirs.id)
    assert raised.value.status_code == 404
    assert raised.value.code == "not_found"


def test_get_or_404_on_a_missing_id(db: Session, user: User) -> None:
    with pytest.raises(AppError) as raised:
        get_or_404(db, OAuthCredential, user, uuid.uuid4())
    assert raised.value.status_code == 404
