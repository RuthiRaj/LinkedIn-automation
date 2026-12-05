"""Symmetric encryption for secrets at rest (LinkedIn tokens, user API keys).

Fernet = AES-128-CBC + HMAC-SHA256. `MultiFernet` lets us rotate the key without
invalidating every stored token: the first key encrypts, all keys decrypt.
"""

from __future__ import annotations

from collections.abc import Sequence

from cryptography.fernet import Fernet, MultiFernet


class SecretBox:
    def __init__(self, keys: Sequence[str]) -> None:
        if not keys:
            raise ValueError("SecretBox requires at least one key")
        self._fernet = MultiFernet([Fernet(key.encode()) for key in keys])

    def encrypt(self, plaintext: str | bytes) -> bytes:
        data = plaintext.encode() if isinstance(plaintext, str) else plaintext
        return self._fernet.encrypt(data)

    def decrypt(self, token: bytes) -> str:
        return self._fernet.decrypt(token).decode()

    def rotate(self, token: bytes) -> bytes:
        """Re-encrypt with the current primary key."""
        return self._fernet.rotate(token)

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode()
