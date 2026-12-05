"""Session-bound CSRF tokens.

The token is an HMAC of a constant, keyed by the session's own secret. It is
returned to the SPA by GET /auth/me and must be echoed in `X-CSRF-Token` on
every state-changing request.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

from app.db.models.user import AuthSession

CSRF_HEADER = "X-CSRF-Token"
_MESSAGE = b"csrf"


def csrf_token(session: AuthSession) -> str:
    digest = hmac.new(session.csrf_secret, _MESSAGE, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode()


def verify_csrf(session: AuthSession, token: str | None) -> bool:
    if not token:
        return False
    # Compare bytes: compare_digest raises TypeError on non-ASCII str input,
    # which would turn a junk header into a 500 instead of a clean 403.
    try:
        provided = token.encode("ascii")
    except UnicodeEncodeError:
        return False
    return hmac.compare_digest(csrf_token(session).encode("ascii"), provided)
