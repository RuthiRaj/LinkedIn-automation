# LinkedIn app setup

Everything here uses **official** LinkedIn interfaces only. If a step would
require scraping, browser automation or an unofficial API, it is not in this
document.

Verified against LinkedIn's own documentation on **2026-12-04**. LinkedIn changes
its API surface regularly; re-check before each phase that touches it.

## 1. Create the app

1. Go to <https://www.linkedin.com/developers/apps> and choose **Create app**.
2. Link it to a LinkedIn Page you administer. A personal profile is not enough.
3. Once created, open **Auth** and copy the **Client ID** and **Primary Client
   Secret** into `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET`.

## 2. Request products

| Product                        | Scope              | Needed for        |
| ------------------------------ | ------------------ | ----------------- |
| Sign In with LinkedIn using OpenID Connect | `openid profile email` | Phase 1 sign-in |
| Share on LinkedIn              | `w_member_social`  | Phase 4 publishing |

Request **both now**. Sign-in is granted immediately; Share on LinkedIn goes
through review and can take days. Publishing degrades gracefully while it is
pending: the app simply shows "publishing is not enabled yet".

Notes from the docs:

- `profile` returns name, given/family name, picture and locale.
- `email` may be absent, and `email_verified` may be absent or false. The app
  must work without an email address.
- Sign In with LinkedIn does **not** verify a member's identity. The UI never
  claims that it does.
- OpenID Connect uses **pairwise subject identifiers**. The `sub` claim is stable
  for *this* client, which is all we need as an identity key.

## 3. Redirect URIs

LinkedIn requires redirect URIs to be **absolute HTTPS URLs**, with no query
parameters and no fragment, matching byte-for-byte. `http://localhost` is not
reliable.

Register, in **Auth → OAuth 2.0 settings → Authorized redirect URLs**:

```
https://<api-service>.onrender.com/api/v1/auth/linkedin/callback
https://<preview-service>.onrender.com/api/v1/auth/linkedin/callback
```

If you deploy the SPA separately on Vercel with the `/api` rewrite, the redirect
URI must use the **web** origin instead, because the OAuth state cookie lives on
that origin:

```
https://<web>.vercel.app/api/v1/auth/linkedin/callback
```

## 4. Local development

LinkedIn needs HTTPS, so use a tunnel:

```bash
cloudflared tunnel --url http://localhost:8000
# or: ngrok http 8000
```

Register the tunnel URL as a redirect URI, then set it in `backend/.env`:

```
LINKEDIN_REDIRECT_URI=https://<tunnel-host>/api/v1/auth/linkedin/callback
```

The tunnel host changes on restart with the free tiers, so re-register it or use
a named tunnel.

## 5. What the app does with the token

- Authorization codes live **30 minutes** and are single-use. The callback
  exchanges the code immediately; there are no retry loops.
- Member access tokens live **60 days** (`expires_in: 5184000`).
- Standard apps get **no refresh token** — programmatic refresh is
  partner-only. The app stores `token_expires_at` and shows a "reconnect
  LinkedIn" prompt seven days before expiry instead of failing silently.
- Tokens are encrypted with Fernet before they are stored, and are never logged.
  The log formatter redacts bearer tokens, cookies and query parameters.

## 6. Publishing (Phase 4, for reference)

- `POST https://api.linkedin.com/rest/posts`
- Required headers: `Authorization: Bearer …`, `LinkedIn-Version: YYYYMM`,
  `X-Restli-Protocol-Version: 2.0.0`.
- Success is `201`, and the post URN is returned in the **`x-restli-id`**
  response header, not the body.
- Our flow adds two gates before the call: a `publish-check` that returns an
  `intent_token`, then a confirm call that echoes it. Hard cap: five publishes
  per user per day.

## 7. Quarterly version bump

`LINKEDIN_API_VERSION` defaults to `202611`. LinkedIn sunsets old versions
roughly a year after release (`202601` sunsets 2027-01-15). Each quarter:

1. Read the current moniker at
   <https://learn.microsoft.com/en-us/linkedin/marketing/versioning>.
2. Bump `LINKEDIN_API_VERSION` in `render.yaml` and `.env.example`.
3. Run the publishing tests and one manual publish on a test account.

## 8. Real-world login checklist

Automated tests cover the OAuth flow against a fake LinkedIn. This is the
manual pass that proves it works against the **real** one. Run it after the
first deploy, after changing redirect URIs, and once per phase that touches
auth.

1. **Deploy the backend** (Render free tier) and note its base URL.
2. **Register the redirect URI** in the LinkedIn app settings — Auth →
   OAuth 2.0 settings:
   `https://<service>.onrender.com/api/v1/auth/linkedin/callback`.
   It must match byte-for-byte: HTTPS, no trailing slash, no query string.
3. **Set the environment** on the service: `LINKEDIN_CLIENT_ID`,
   `LINKEDIN_CLIENT_SECRET`, `LINKEDIN_REDIRECT_URI` (same URL as step 2),
   `APP_BASE_URL`, and a generated `ENCRYPTION_KEY`.
4. **Open the deployed app**, choose "Sign in with LinkedIn", and complete the
   real consent screen with a real account.
5. **Expect**: a redirect back to `/app`, the header showing your name, and
   `GET /api/v1/auth/me` returning `linkedin_connected: true`.
6. **Refresh the page** — the session cookie must survive a reload.
7. **Sign out**, then sign in again — a new session must start cleanly.
8. **Sign in a second time 31+ days later** (or simulate by clearing
   `last_seen_at`): the app must show the session as expired, not an error.
9. **Token expiry path**: when the stored access token is within 7 days of
   expiry (or `token_expires_at` is edited to the past in the database), the
   header must show the **"Reconnect LinkedIn"** prompt instead of failing
   silently.
10. **Failure paths**: cancel on the consent screen (`user_cancelled_login`)
    and submit a tampered `state` — both must land on `/login?error=<code>`
    with a readable message, never a blank page.

## 9. Verification log

| Claim | Reality (2026-12-04) |
| --- | --- |
| PKCE is supported | Not advertised in the OAuth docs or the OIDC discovery document. Not used. |
| Redirect URI may be `http://localhost` | Unreliable; HTTPS required. Tunnel for dev. |
| Auth code lifetime | 30 minutes, single-use. |
| Token lifetime | 60 days, no refresh token for standard apps. |
| `email` is always present | Optional. Handled as optional. |
| OIDC verifies identity | LinkedIn states it does not. |
| `LinkedIn-Version` | Mandatory on `/rest/*`, `YYYYMM`, latest moniker 2026-11. |
| Post URN | In the `x-restli-id` header, not the body. |
