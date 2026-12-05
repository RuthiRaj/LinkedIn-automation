"""Sign in with LinkedIn (OpenID Connect) and session lifecycle.

Security properties:
- `state` is 256 bits, single-use, and bound to an HttpOnly cookie with a 10 min TTL.
- The callback validates state *before* exchanging the code.
- The access token is encrypted before it touches the database.
- Sign-out deletes the session row, so a stolen cookie stops working immediately.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import Settings
from app.core.csrf import csrf_token
from app.core.sessions import (
    clear_session_cookie,
    create_session,
    revoke_session,
    set_session_cookie,
)
from app.deps import CsrfProtected, DbDep, RateLimitAuthStart, SecretBoxDep, SessionDep, SettingsDep
from app.errors import AppError
from app.schemas.auth import MeOut, UserOut
from app.services.accounts import (
    linkedin_connected,
    store_linkedin_credential,
    upsert_linkedin_user,
)
from app.services.linkedin_oauth import (
    build_authorize_url,
    exchange_code,
    fetch_userinfo,
)

router = APIRouter(prefix="/auth", tags=["auth"])

STATE_MAX_AGE = 600  # seconds

#: Only these reach the login page. Anything else becomes a generic code, so a
#: crafted `?error=` cannot put arbitrary text in front of the user.
LINKEDIN_ERROR_CODES = frozenset(
    {
        "access_denied",
        "invalid_request",
        "invalid_scope",
        "server_error",
        "temporarily_unavailable",
        "unauthorized_client",
        "unsupported_response_type",
        "user_cancelled_login",
        "user_cancelled_authorize",
    }
)

#: Our own fixed codes, so the SPA can show a specific, safe message.
APP_ERROR_CODES = frozenset(
    {
        "invalid_state",
        "missing_code",
        "linkedin_unavailable",
        "linkedin_bad_response",
        "linkedin_code_rejected",
        "linkedin_token_rejected",
        "account_conflict",
    }
)

REDIRECTABLE_ERROR_CODES = LINKEDIN_ERROR_CODES | APP_ERROR_CODES


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.derive_key("oauth-state"), salt="oauth-state")


def _hash_ip(request: Request, settings: Settings) -> bytes | None:
    client = request.client
    if client is None or not client.host:
        return None
    return hmac.new(
        settings.derive_key("ip-hash"), client.host.encode("utf-8"), hashlib.sha256
    ).digest()


def _login_error_redirect(settings: Settings, code: str) -> RedirectResponse:
    safe_code = code if code in REDIRECTABLE_ERROR_CODES else "login_failed"
    response = RedirectResponse(
        f"{settings.app_base_url}/login?error={quote(safe_code)}", status_code=302
    )
    response.delete_cookie(settings.state_cookie_name, path=settings.state_cookie_path)
    return response


@router.get("/linkedin/authorize", dependencies=[RateLimitAuthStart])
def authorize(settings: SettingsDep) -> RedirectResponse:
    if not settings.linkedin_client_id or not settings.linkedin_client_secret:
        raise AppError(
            503,
            "linkedin_not_configured",
            "LinkedIn sign-in is not configured on this server.",
        )

    state = secrets.token_urlsafe(32)
    response = RedirectResponse(build_authorize_url(settings, state), status_code=302)
    response.set_cookie(
        key=settings.state_cookie_name,
        value=_serializer(settings).dumps(state),
        max_age=STATE_MAX_AGE,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=settings.state_cookie_path,
    )
    return response


@router.get("/linkedin/callback")
def callback(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    box: SecretBoxDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    stored_state = request.cookies.get(settings.state_cookie_name)
    verified = False
    if stored_state and state:
        try:
            expected = _serializer(settings).loads(stored_state, max_age=STATE_MAX_AGE)
            # Compare bytes: compare_digest raises TypeError on non-ASCII str,
            # which would turn a junk `state` into a 500.
            verified = hmac.compare_digest(str(expected).encode("ascii"), state.encode("ascii"))
        except (BadSignature, SignatureExpired, UnicodeEncodeError):
            verified = False

    if not verified:
        return _login_error_redirect(settings, "invalid_state")

    if error:
        return _login_error_redirect(settings, error)
    if not code:
        return _login_error_redirect(settings, "missing_code")

    try:
        token = exchange_code(settings, code)
        profile = fetch_userinfo(token.access_token)
        # One transaction: member + credential + session, or nothing at all.
        user = upsert_linkedin_user(db, profile, commit=False)
        store_linkedin_credential(db, user, token, box, commit=False)
        _session, raw_token = create_session(
            db,
            user,
            settings,
            ip_hash=_hash_ip(request, settings),
            user_agent=request.headers.get("user-agent"),
        )
    except AppError as exc:
        return _login_error_redirect(settings, exc.code)

    response = RedirectResponse(f"{settings.app_base_url}/app", status_code=302)
    set_session_cookie(response, settings, raw_token)
    response.delete_cookie(settings.state_cookie_name, path=settings.state_cookie_path)
    return response


@router.get("/me", response_model=MeOut)
def me(session: SessionDep, db: DbDep) -> MeOut:
    user = session.user
    return MeOut(
        user=UserOut.model_validate(user),
        csrf_token=csrf_token(session),
        linkedin_connected=linkedin_connected(db, user),
    )


@router.post("/logout", status_code=204, dependencies=[CsrfProtected])
def logout(
    response: Response,
    session: SessionDep,
    db: DbDep,
    settings: SettingsDep,
) -> None:
    revoke_session(db, session)
    clear_session_cookie(response, settings)
