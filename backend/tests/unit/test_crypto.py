from __future__ import annotations

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.core.crypto import SecretBox


def test_roundtrip() -> None:
    box = SecretBox([Fernet.generate_key().decode()])
    token = box.encrypt("AQV-secret-token")
    assert token != b"AQV-secret-token"
    assert box.decrypt(token) == "AQV-secret-token"


def test_ciphertext_is_not_deterministic() -> None:
    box = SecretBox([Fernet.generate_key().decode()])
    assert box.encrypt("same") != box.encrypt("same")


def test_wrong_key_cannot_decrypt() -> None:
    first = SecretBox([Fernet.generate_key().decode()])
    second = SecretBox([Fernet.generate_key().decode()])
    with pytest.raises(InvalidToken):
        second.decrypt(first.encrypt("secret"))


def test_rotation_reads_old_key_and_writes_new_one() -> None:
    old_key = Fernet.generate_key().decode()
    new_key = Fernet.generate_key().decode()
    old_box = SecretBox([old_key])
    rotated = SecretBox([new_key, old_key])

    legacy = old_box.encrypt("token-from-before-rotation")
    assert rotated.decrypt(legacy) == "token-from-before-rotation"

    fresh = rotated.rotate(legacy)
    assert SecretBox([new_key]).decrypt(fresh) == "token-from-before-rotation"


def test_empty_key_list_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one key"):
        SecretBox([])
