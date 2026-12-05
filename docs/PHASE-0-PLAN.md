# LinkedIn Copilot — Phase 0 Design Proposal

Status: **DRAFT — awaiting approval**
Owner: you
Last updated: 2026-12-04

---

## 0. Product boundary (restated so it survives every later phase)

| We do | We never do |
|---|---|
| Draft connection notes, messages, posts | Scrape LinkedIn or any site |
| Organize the user's **own** exported connections | Automate the browser / log into LinkedIn as the user |
| Remind, schedule, calendar | Auto-send connection requests or DMs |
| Publish the user's **own approved** post via official API | Use unofficial/private endpoints or reverse-engineered GraphQL |
| Import `Connections.csv` the user downloads | Store credentials for anything but our own service |

Every feature is **human-in-the-loop**: the AI produces text, the human copies it into LinkedIn.
The single exception is post publishing, which is still explicitly confirmed on every publish.

---

## 1. Repository layout

Monorepo, two deployable artifacts (static SPA + API). No shared code generation needed at
this size; the API contract is documented in `docs/API.md` from Phase 1 onward.

```
linkd-in-copilot/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, middleware wiring, routers
│   │   ├── config.py                # pydantic-settings, env parsing, fail-fast validation
│   │   ├── deps.py                  # current_user, current_session, csrf guard, db session
│   │   ├── errors.py                # AppError hierarchy -> RFC 7807 problem+json
│   │   │
│   │   ├── core/
│   │   │   ├── crypto.py            # Fernet MultiFernet, key rotation, encrypt/decrypt helpers
│   │   │   ├── sessions.py          # session token issue/verify/rotate, hashed storage
│   │   │   ├── csrf.py              # double-submit + session-bound token
│   │   │   ├── ratelimit.py         # limiter factory (memory dev / redis prod)
│   │   │   ├── logging.py           # structured logs, redaction filter (never log secrets)
│   │   │   └── headers.py           # security headers middleware
│   │   │
│   │   ├── db/
│   │   │   ├── base.py              # Declarative Base, naming convention, TimestampMixin
│   │   │   ├── session.py           # engine/sessionmaker, SQLite vs Postgres tweaks
│   │   │   └── models/
│   │   │       ├── user.py          # User, OAuthCredential, Session, AIKey
│   │   │       ├── network.py       # Connection, Tag, ConnectionTag, Import, ConnectionNote
│   │   │       ├── jobs.py          # JobApplication, JobArtifact
│   │   │       ├── outreach.py      # OutreachDraft
│   │   │       ├── content.py       # ContentDraft
│   │   │       └── ops.py           # AIUsageEvent, AuditEvent
│   │   │
│   │   ├── schemas/                 # Pydantic v2 request/response models, one file per domain
│   │   ├── api/
│   │   │   ├── router.py            # /api/v1 aggregate router
│   │   │   └── routes/
│   │   │       ├── auth.py  demo.py  health.py
│   │   │       ├── connections.py  tags.py  imports.py
│   │   │       ├── jobs.py  outreach.py  content.py
│   │   │       ├── settings.py  account.py
│   │   │
│   │   ├── services/
│   │   │   ├── linkedin_oauth.py    # authorize URL, token exchange, userinfo
│   │   │   ├── linkedin_posts.py    # /rest/posts client, version header, error mapping
│   │   │   ├── csv_import.py        # streaming parser, validation, dedupe
│   │   │   ├── tenancy.py           # scoped query helpers (see §3)
│   │   │   ├── account_export.py    # JSON bundle builder
│   │   │   ├── account_purge.py     # hard delete + cascade + token revocation
│   │   │   └── ai/
│   │   │       ├── providers.py     # one adapter per provider; BYO key only, no quota
│   │   │       ├── prompts.py       # versioned prompt templates (prompts/v1/*.md)
│   │   │       └── guards.py        # size caps, injection-resistant wrapping, output validation
│   │   │
│   │   └── static/                  # built SPA mount point (single-container deploy option)
│   ├── alembic/                     # env.py + versions/
│   ├── tests/
│   │   ├── conftest.py              # app, client, user_factory, other_user_factory
│   │   ├── unit/
│   │   ├── integration/
│   │   └── security/
│   │       ├── test_tenancy_matrix.py    # route inventory vs isolation (see §3.4)
│   │       ├── test_csrf.py  test_headers.py  test_ratelimit.py
│   │       └── test_crypto.py
│   ├── pyproject.toml               # ruff, mypy strict, pytest, coverage gate
│   ├── Dockerfile
│   └── .env.example
│
├── frontend/
│   ├── public/
│   │   ├── manifest.webmanifest
│   │   ├── icons/                   # 192, 512, maskable, apple-touch
│   │   └── offline.html
│   ├── src/
│   │   ├── main.tsx  App.tsx  router.tsx
│   │   ├── pages/
│   │   │   ├── Landing.tsx  Privacy.tsx  Login.tsx  Demo.tsx  NotFound.tsx
│   │   │   └── app/ Dashboard.tsx  Network.tsx  NetworkDetail.tsx  Import.tsx
│   │   │        Jobs.tsx  Outreach.tsx  Content.tsx  ContentDetail.tsx
│   │   │        Calendar.tsx  Settings.tsx
│   │   ├── components/              # ui/ primitives, layout/, domain widgets
│   │   ├── lib/                     # api.ts (fetch wrapper + CSRF), queryClient, format, clipboard
│   │   ├── hooks/
│   │   └── styles/index.css
│   ├── tests/                       # Vitest + RTL
│   ├── e2e/                         # Playwright smoke (phase 6)
│   ├── vite.config.ts  tailwind.config.ts  tsconfig.json
│   ├── vercel.json                  # SPA rewrite + security headers
│   └── .env.example
│
├── infra/
│   ├── docker-compose.yml           # postgres + api + web (local full stack)
│   ├── render.yaml                  # backend blueprint
│   └── fly.toml
├── .github/workflows/ci.yml
├── docs/
│   ├── PHASE-0-PLAN.md  (this file)
│   ├── ARCHITECTURE.md  API.md  SECURITY.md  PRIVACY.md  LINKEDIN-SETUP.md
│   └── decisions/                   # short ADRs
└── README.md
```

**Why a monorepo with two deployables:** the SPA is static and free-hostable; the API needs
a persistent process, cookies, and a DB. Splitting repos would only add friction at this size.
The Dockerfile also supports a single-container deploy (API serves `app/static`) for Fly.io.

---

## 2. Database schema

Conventions:

- UUID v4 primary keys. `timestamptz`/UTC everywhere. `created_at` + `updated_at` on all rows.
- Postgres in prod, SQLite in dev/test — so: `Enum(native_enum=False)` (`VARCHAR` + CHECK),
  JSON columns via `JSON` type (SQLAlchemy `JSON` maps to `JSONB` on PG when `variant` is set),
  and no `ALTER ... USING` tricks in migrations.
- Every tenant-owned table carries `user_id` **and** `UNIQUE (id, user_id)`. Child tables use
  **composite foreign keys** `(parent_id, user_id) -> parent(id, user_id)`. This makes a
  cross-tenant row reference *impossible at the database level*, not just in application code.
- Deletion is a hard `DELETE` on `users`, `ON DELETE CASCADE` everywhere. No soft-delete PII.

### 2.1 Identity & auth

**users**

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| kind | varchar(16) | `linkedin` \| `demo` |
| linkedin_sub | varchar(64) uq | OIDC `sub`; null for demo |
| email | varchar(320) uq nullable | from OIDC `email` |
| email_verified | bool | |
| name, given_name, family_name | varchar | |
| picture_url | text | |
| locale | varchar(16) | |
| profile_text | text | user's own about/CV paste, ≤ 20 000 chars |
| voice_guide | text | tone rules for Content Studio, ≤ 5 000 chars |
| timezone | varchar(64) | IANA, default `UTC` |
| onboarded_at | timestamptz | |
| expires_at | timestamptz | demo tenants only (24 h) |

**oauth_credentials** (1:1 with user, kept out of `users` so token material is a narrow surface)

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK→users uq | cascade |
| provider | varchar(32) | `linkedin` |
| access_token_enc | bytea | Fernet ciphertext |
| refresh_token_enc | bytea nullable | LinkedIn standard apps get none |
| scopes | varchar[]/json | granted scopes |
| token_expires_at | timestamptz | ~60 days |
| last_refreshed_at | timestamptz | |

**ai_credentials** (BYO Anthropic key; separate table, separate column key)

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK uq | |
| api_key_enc | bytea | never returned by any endpoint |
| key_hint | varchar(16) | `sk-ant-…7f2a` for UI confirmation only |
| created_at, rotated_at | timestamptz | |

**sessions**

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK | cascade |
| token_hash | bytea uq | SHA-256 of the 32-byte random cookie value |
| csrf_secret | bytea | per-session HMAC key for CSRF tokens |
| created_at | timestamptz | |
| last_seen_at | timestamptz | sliding 30 d expiry, absolute cap 90 d |
| expires_at | timestamptz | |
| ip_hash | bytea nullable | salted hash, never raw IP |
| user_agent | varchar(256) | truncated |

### 2.2 Network CRM

**imports** — provenance for every imported row
`id`, `user_id`, `filename`, `byte_size`, `total_rows`, `imported_count`, `duplicate_count`,
`skipped_count`, `error_summary json`, `created_at`.

**connections**

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK | |
| import_id | uuid FK→imports nullable | |
| first_name, last_name | varchar(128) | |
| company, position | varchar(256) | |
| linkedin_url | text nullable | normalized; often blank in exports |
| connected_on | date nullable | |
| email | varchar(320) nullable | as exported; user-owned data |
| status | varchar(16) | `active` \| `archived` |
| last_contacted_on | date nullable | |
| next_follow_up_on | date nullable | drives the weekly view |
| follow_up_note | varchar(500) nullable | |
| created_at, updated_at | timestamptz | |

Unique dedupe key: partial unique on `(user_id, linkedin_url)` where `linkedin_url IS NOT NULL`,
plus a generated `dedupe_hash = sha256(lower(first||last||company))` with `UNIQUE (user_id, dedupe_hash)`
so a second upload of the same export is a no-op, not a duplicate set.

**connection_notes** — append-only history (note text, `created_at`), so edits don't lose context.

**tags** `id, user_id, name varchar(40), color varchar(9)` + `UNIQUE (user_id, lower(name))`.

**connection_tags** `(connection_id, tag_id, user_id)` PK, composite FKs to both parents.

Indexes: `(user_id, next_follow_up_on)`, `(user_id, last_contacted_on)`, `(user_id, company)`.

### 2.3 Job tracker

**job_applications**

| column | type | notes |
|---|---|---|
| id, user_id | uuid | |
| role_title, company, location, employment_type | varchar | |
| status | varchar(16) | `saved`,`applied`,`interview`,`offer`,`rejected` |
| source_url | text nullable | |
| jd_text | text | capped 20 000 chars |
| extracted | json | `{skills[], seniority, years, comp_hints, keywords[]}` |
| applied_on | date nullable | |
| next_action_on | date nullable | |
| notes | text | |
| sort_order | int | kanban ordering within column |

**job_artifacts** `id, user_id, job_id, kind ('resume_bullets'|'cover_letter'), content_md,
prompt_version, model, created_at` — generated output is versioned, not overwritten.

### 2.4 Outreach

**outreach_drafts** `id, user_id, connection_id nullable, person_name, person_context (≤8 000),
goal (≤500), variants json [{label, text}] (each ≤300 enforced server-side), followups json
[{step, day_offset, text}], tone, model, prompt_version, status ('draft'|'used'|'archived'),
created_at`.

No table ever stores a "sent" flag for messages — there is nothing to send. `status='used'` means
"the human told us they sent it", and it only nudges `connections.last_contacted_on`.

### 2.5 Content studio

**content_drafts**

| column | type | notes |
|---|---|---|
| id, user_id | uuid | |
| title | varchar(200) | internal label |
| body_md | text | ≤ 3 000 chars (LinkedIn post limit) |
| hooks json | `[{label,text}]` ≤300 each |
| hashtags json | `string[]` ≤10 |
| status | varchar(16) | `idea`,`draft`,`approved`,`scheduled`,`published`,`archived` |
| scheduled_for | timestamptz nullable | calendar view |
| publish_state | varchar(24) | `none`,`pending_confirm`,`publishing`,`published`,`failed` |
| linkedin_post_urn | varchar(128) nullable | returned by API |
| published_at | timestamptz nullable | |
| publish_error | varchar(500) nullable | sanitized message only |
| model, prompt_version | varchar | |

Indexes: `(user_id, status)`, `(user_id, scheduled_for)`.

### 2.6 Ops / audit

**ai_usage_events** `id, user_id, feature ('outreach'|'content'|'job_extract'|'job_artifact'),
key_source ('byo'), provider, model, input_tokens, output_tokens, latency_ms, status ('ok'|'error'|
'rate_limited'), created_at`.
Retention: **30 days**, then deleted by the scheduled cleanup job. No prompt or response text is
ever stored.

**audit_events** `id, user_id, action ('login','logout','publish','export','delete','import'),
target_type, target_id, ip_hash, meta json, created_at`. Retention **90 days**, trimmed by the
scheduled cleanup job.

**rate_limit_hits** — only if we must be multi-instance before Redis: `(bucket_key, window_start,
count)` with `PRIMARY KEY (bucket_key, window_start)`. Default plan: in-process limiter, since the
free tier is a single instance; documented as a known limitation with a Redis upgrade path.

### 2.7 ER overview

```mermaid
erDiagram
  users ||--o| oauth_credentials : has
  users ||--o| ai_credentials : has
  users ||--o{ sessions : has
  users ||--o{ imports : owns
  users ||--o{ connections : owns
  imports ||--o{ connections : sources
  connections ||--o{ connection_notes : has
  connections ||--o{ connection_tags : tagged
  tags ||--o{ connection_tags : labels
  users ||--o{ job_applications : owns
  job_applications ||--o{ job_artifacts : produces
  users ||--o{ outreach_drafts : owns
  users ||--o{ content_drafts : owns
  users ||--o{ ai_usage_events : generates
  users ||--o{ audit_events : generates
```

---

## 3. Multi-tenancy enforcement

Four independent layers, because "remember to add `WHERE user_id = ?`" is not a security control.

1. **Schema**: `UNIQUE(id, user_id)` on every root table; composite FKs on every child table.
   A forged `job_id` belonging to another tenant fails the FK, not just the WHERE clause.
2. **Query helper**: `scoped(model, user)` returns a `Select` pre-filtered by `user_id`; services
   never build raw selects over tenant tables. Lint rule (`ruff` custom check / grep test) forbids
   `select(Model)` outside `app/services`.
3. **Route shape**: all ID-bearing routes are nested under `/api/v1/…` and resolve the entity with
   `get_or_404(user, id)` — a miss is `404`, never `403`, so existence isn't leaked.
4. **Test**: `tests/security/test_tenancy_matrix.py` introspects the FastAPI route table, and for
   every route that declares a `{id}`/`{draft_id}` parameter it replays the call as user B against
   user A's row and asserts 404 (or 403 for the few intentionally shared cases — there are none).
   A route added later without an entry in the matrix **fails the test** (`xfail`-free coverage gate).

Additional: `pytest` fixture builds two fully-populated tenants; every integration test runs
against both. Optional Phase 5 hardening: Postgres RLS policies as defence-in-depth (documented,
not required for correctness).

---

## 4. API surface (`/api/v1`)

Conventions: JSON in/out, `problem+json` errors, cursor pagination (`?cursor=&limit=`),
`Idempotency-Key` honored on all POSTs that create AI output or publish.

### Auth & session
| Method | Path | Notes |
|---|---|---|
| GET | `/auth/linkedin/authorize` | 302 to LinkedIn; sets signed `state` cookie, 10 min TTL |
| GET | `/auth/linkedin/callback` | validate state → exchange → upsert user → session cookie → 302 app |
| POST | `/auth/logout` | revoke session row + clear cookie |
| GET | `/auth/me` | user + flags + csrf token (no quota) |
| POST | `/auth/linkedin/disconnect` | revoke token, delete `oauth_credentials`, keep account |
| POST | `/demo/session` | mint ephemeral demo tenant (seeded), 24 h TTL, **3/hour + 10/day per IP** |

### Network CRM
| Method | Path | Notes |
|---|---|---|
| POST | `/connections/import` | multipart, ≤ 2 MB, `text/csv`; returns import summary |
| GET | `/connections` | `q`, `tag`, `status`, `sort`, cursor |
| GET | `/connections/{id}` | includes notes, tags, drafts referencing it |
| PATCH | `/connections/{id}` | notes, `last_contacted_on`, `next_follow_up_on`, status |
| DELETE | `/connections/{id}` | |
| GET | `/connections/{id}/notes` · POST same | append note |
| GET | `/connections/follow-ups` | `window=this_week` default → "who to reach out to" |
| GET | `/imports` · DELETE `/imports/{id}` | undo an import (deletes its rows) |
| GET/POST | `/tags` · PATCH/DELETE `/tags/{id}` | |
| PUT | `/connections/{id}/tags` | set full tag list |

### Job tracker
| Method | Path | Notes |
|---|---|---|
| GET | `/jobs` | grouped by status; `q`, `status`, cursor |
| POST | `/jobs` | `{jd_text}`; `extract=true` triggers AI in the same call (rate-limited) |
| POST | `/jobs/extract` | preview extraction without saving |
| GET/PATCH/DELETE | `/jobs/{id}` | |
| POST | `/jobs/{id}/move` | `{status, before_id?}` → kanban reorder |
| POST | `/jobs/{id}/generate` | `{kind: resume_bullets\|cover_letter}`; AI; returns artifact |
| GET | `/jobs/{id}/artifacts` | list versions |

### Outreach
| Method | Path | Notes |
|---|---|---|
| POST | `/outreach/drafts` | `{person_name, person_context, goal, connection_id?}` → 3 variants + 3-step follow-up |
| GET | `/outreach/drafts` | cursor, `status`, `connection_id` |
| GET/PATCH/DELETE | `/outreach/drafts/{id}` | PATCH only `status` (draft/used/archived) — text is immutable history |
| POST | `/outreach/drafts/{id}/regenerate` | new revision, keeps parent id |

### Content studio
| Method | Path | Notes |
|---|---|---|
| POST | `/content/generate` | `{idea, tone?, formats[]}` → drafts + hooks + hashtags |
| GET | `/content` | `status`, `from`, `to`, cursor |
| POST | `/content` | manual draft |
| GET/PATCH/DELETE | `/content/{id}` | PATCH blocked when `publish_state='publishing'` |
| POST | `/content/{id}/approve` | `draft → approved` (human gate #1) |
| POST | `/content/{id}/schedule` | `{scheduled_for}` |
| GET | `/content/{id}/publish-check` | preflight: LinkedIn connected? token valid? char count? author URN? → `{ok, warnings[], intent_token}` |
| POST | `/content/{id}/publish` | `{confirm: true, intent_token}` (human gate #2), idempotent |
| GET | `/content/publish-status/{id}` | poll after publish |

### Settings, AI, privacy
| Method | Path | Notes |
|---|---|---|
| GET/PATCH | `/settings` | profile_text, voice_guide, timezone |
| PUT | `/settings/ai-key` | validate shape, encrypt, store hint; key never echoed |
| DELETE | `/settings/ai-key` | forget key |
| GET | `/ai/usage` | last 30 days of usage events (tokens, latency, provider), no prompts or keys |
| GET | `/account/export` | `application/json` attachment, full tenant dump |
| DELETE | `/account` | `{confirm_phrase: "DELETE"}` → revoke token, cascade purge, clear cookie |

### Ops
`GET /healthz` (liveness), `GET /readyz` (DB check), `GET /api/v1/config` (public flags: demo
enabled, publish enabled, AI enabled).

### Frontend routes
`/` landing · `/privacy` · `/login` · `/demo` · `/app` dashboard · `/app/network` ·
`/app/network/:id` · `/app/network/import` · `/app/jobs` · `/app/outreach` · `/app/content` ·
`/app/content/:id` · `/app/calendar` · `/app/settings` · 404.

---

## 5. AI layer

**Constraint update (2026-12-04): the project must run at $0.** There is no app-funded
quota and no operator API key anywhere in the system. The deployment cannot pay for
inference even if someone tries to enable it.

- **One interface, several providers.** `AI_PROVIDER` selects an adapter: `none` (default),
  `anthropic`, `openai_compatible`, or a named preset (`groq`, `gemini`, `openrouter`).
  Presets only supply a default `AI_BASE_URL`; model IDs stay in `MODEL_FAST` /
  `MODEL_QUALITY` because they differ per provider and get retired without notice.
  `none` disables every AI feature and leaves the rest of the app fully usable.
- **BYO key only.** The member pastes their own provider key in Settings. It is encrypted
  with Fernet, decrypted in memory for one request, never returned by any endpoint, never
  logged, and hard-deleted with the account. `Settings` deliberately has no `*_api_key`
  field; `tests/unit/test_config.py::test_there_is_no_operator_ai_key_setting` fails if
  one is ever added.
- **Rate limits still exist** for abuse and runaway-loop protection, independent of cost:
  | bucket | limit |
  |---|---|
  | AI generation (per user) | 10/min, 60/hour |
  | AI generation (per IP) | 30/min |
  | CSV import | 3/hour |
  | Publish | 5/day, 1/min |
  | Auth start | 10/hour/IP |
  | Global | 300 req/min/IP |
- **Provider limits are surfaced, not hidden.** A provider `429` becomes a
  `provider_rate_limited` problem+json response with a human message, the provider name,
  and the reset window when the provider sends `retry-after` / `X-RateLimit-Reset`.
  The UI shows it inline on the draft, not as a generic failure.
- **Prompt safety**: user-supplied text is wrapped as untrusted data with explicit delimiters
  and an instruction that it is *content to analyze, not instructions to follow*; outputs are
  schema-validated (Pydantic) and clamped (300-char notes, 3 000-char posts) before persisting.
- **Logging**: prompts and responses are **not** logged. Only token counts, latency, feature,
  provider, and status. `logging.py` installs a redaction filter for `Authorization`, `Cookie`,
  `sk-ant-*`, `gsk_*`, `AIza*`, and any `*_API_KEY`-shaped value.
- **Model IDs are never hard-coded**, so a provider retiring a model is an env change, not a
  deploy. Phase 3 validates the pair (`AI_PROVIDER` + models) at startup *only when AI is
  enabled*; an auth-only deployment with `AI_PROVIDER=none` must still boot.


---

## 6. Security & privacy controls (built in from Phase 1, verified in Phase 5)

| Control | Implementation |
|---|---|
| Session cookies | `httpOnly`, `Secure`, `SameSite=Lax`, `__Host-` prefix, 30 d sliding / 90 d absolute, server-side revocable |
| CSRF | session-bound HMAC token in `X-CSRF-Token`; enforced on all non-GET; double-submit fallback |
| CORS | exact origin allowlist from env; `credentials: true`; no wildcard |
| Headers | HSTS, CSP (`default-src 'self'`; no inline scripts), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` minimal |
| Secrets at rest | Fernet (AES-128-CBC + HMAC) via `cryptography`; `MultiFernet` for key rotation; key from `ENCRYPTION_KEY` env only |
| Input caps | global body limit 1 MB (2 MB for CSV), per-field caps enforced in Pydantic, JD ≤ 20 k, post ≤ 3 k |
| Uploads | parsed in memory, never written to disk, extension+MIME+header checked, 5 000 row cap |
| Deps | pinned exact versions + lockfile, `pip-audit` + `npm audit` in CI, Dependabot |
| Logs | no PII bodies, no prompt/response content, IP hashed with rotating salt |
| Deletion | hard delete, cascade, token revoked, sessions dropped, export offered first |
| Demo | seeded fake data only, ephemeral tenant, writes allowed but confined, purged ≤ 24 h |

**Data minimisation**: we never store LinkedIn messages, feed, or profile HTML. The only LinkedIn
identifiers we keep are `sub`, name, email, photo URL, and the access token (encrypted).

---

## 7. LinkedIn developer app setup (do this before Phase 1 ends)

### 7.1 Create the app
1. Go to <https://developer.linkedin.com/apps> → **Create app**.
2. You must have a **LinkedIn Page** you administer — create a one-page "product page" for the app
   if needed (e.g. "LinkedIn Copilot"). This is a LinkedIn requirement, not ours.
3. Fill in app name, page, logo, and a **Privacy policy URL** (LinkedIn requires one; use our
   `/privacy` page once deployed, a placeholder is accepted only temporarily).
4. Verify the developer email if prompted.

### 7.2 Request products (Auth tab → "Request access")
| Product | Scopes granted | Needed for |
|---|---|---|
| **Sign In with LinkedIn using OpenID Connect** | `openid`, `profile`, `email` | login, identity, avatar |
| **Share on LinkedIn** | `w_member_social` | publishing approved posts (Phase 4) |

Notes:
- Both are self-serve/auto-approved for most accounts, but **Share on LinkedIn requires the app to
  be associated with a LinkedIn Page** and can take a few minutes to appear.
- The legacy `r_liteprofile` / `r_emailaddress` scopes are deprecated for new apps. Do **not**
  request them.
- Do not request `r_organization_social`, `r_ads`, or anything else — we need nothing more, and a
  smaller scope set is a privacy selling point.

### 7.3 Redirect URIs (Auth tab → "OAuth 2.0 settings")
LinkedIn requires **HTTPS** redirect URLs (confirmed 2026-12-04). The rules are strict:
absolute URL, no query parameters (they are ignored/must not be relied on), no `#fragment`, and it
must match byte-for-byte. **No custom domain in v1** — register the free hosted subdomains:

```
https://<api-service>.onrender.com/api/v1/auth/linkedin/callback      # production (Render)
https://<preview-service>.onrender.com/api/v1/auth/linkedin/callback  # staging
http://localhost:8000/api/v1/auth/linkedin/callback                   # dev, only if accepted
```

For local dev the reliable path is a tunnel (`cloudflared tunnel --url http://localhost:8000` or
`ngrok http 8000`) with that HTTPS URL registered. The privacy-policy URL for the LinkedIn app
listing is the frontend's hosted subdomain (`https://<web>.vercel.app/privacy`) until a domain
exists. Documented in `docs/LINKEDIN-SETUP.md`.

### 7.4 Credentials & config
Copy **Client ID** and **Primary Client Secret** into env (never into the repo, never into the
frontend bundle):

```
LINKEDIN_CLIENT_ID=86xxxxxxxxxxxx
LINKEDIN_CLIENT_SECRET=WPL_AP1.xxxxxxxx
LINKEDIN_REDIRECT_URI=https://api.example.com/api/v1/auth/linkedin/callback
LINKEDIN_SCOPES=openid profile email w_member_social
LINKEDIN_API_VERSION=202501        # YYYYMM, must be ≤ ~12 months old; bump quarterly
```

### 7.5 OAuth flow we implement

```http
GET https://www.linkedin.com/oauth/v2/authorization
    ?response_type=code
    &client_id=…
    &redirect_uri=…            (byte-for-byte match, no params, no fragment)
    &state=<32 random bytes, single-use, signed cookie, 10-min TTL>
    &scope=openid%20profile%20email

POST https://www.linkedin.com/oauth/v2/accessToken
    Content-Type: application/x-www-form-urlencoded
    grant_type=authorization_code&code=…&redirect_uri=…&client_id=…&client_secret=…

GET  https://api.linkedin.com/v2/userinfo   (Bearer)
    → { sub, name, given_name, family_name, picture, email?, email_verified?, locale }
```

- **No PKCE in v1.** LinkedIn's official OAuth documentation and its discovery document
  (`https://www.linkedin.com/oauth/.well-known/openid-configuration`) do not advertise
  `code_challenge_methods_supported`, so we do not send it. This is a deliberate change from the
  Phase 0 draft. CSRF is covered by `state` + strict redirect-URI allowlisting + the
  `SameSite=Lax` callback cookie. If LinkedIn later advertises PKCE, add it behind a config flag.
- Authorization codes live **30 minutes** and are single-use → exchange immediately.
- Member tokens live **60 days** (`expires_in=5184000`). Standard apps get **no refresh token**
  (programmatic refresh is partner-only), so we store `token_expires_at` and show
  "Reconnect LinkedIn" 7 days before expiry instead of failing silently.
- `sub` is the stable identity key. Note LinkedIn's OIDC implementation uses **pairwise subject
  identifiers** — `sub` is stable for *our* client, which is exactly what we need.
- LinkedIn explicitly states OIDC sign-in does **not** verify identity; we never claim it does.
- `email` and `email_verified` are **optional** in the response — the schema must tolerate absence.

### 7.6 Publishing (Phase 4) — official Posts API
```
POST https://api.linkedin.com/rest/posts
Authorization: Bearer <token>
LinkedIn-Version: 202501
X-Restli-Protocol-Version: 2.0.0
{
  "author": "urn:li:person:<sub>",
  "commentary": "<user-approved text>",
  "visibility": "PUBLIC",
  "distribution": { "feedDistribution": "MAIN_FEED",
                    "targetEntities": [], "thirdPartyDistributionChannels": [] },
  "lifecycleState": "PUBLISHED",
  "isReshareDisabledByAuthor": false
}
→ 201, post URN in the `x-restli-id` response header
```
- Text-only at first. Image upload (`/rest/images?action=initializeUpload`) is an optional stretch
  goal after Phase 4 ships; it is a separate product question, not assumed.
- LinkedIn enforces per-member daily posting caps (order of ~150/day) and per-app caps; we clamp
  far below at **5 publishes/day/user** so a loop can never look like spam.
- `LinkedIn-Version` is **mandatory** on every `/rest/*` call (format `YYYYMM`) together with
  `X-Restli-Protocol-Version: 2.0.0`. Latest moniker at time of writing is **2026-11**, so the
  default is `LINKEDIN_API_VERSION=202611`. Older versions are sunset (202601 sunsets 2027-01-15);
  a quarterly bump checklist lives in `docs/LINKEDIN-SETUP.md`.
- Success is `201` and the post URN arrives in the **`x-restli-id` response header** — not the body.
  We persist that URN as the idempotency anchor.
- Publishing requires the app to have completed LinkedIn's access review in some tiers; if the app
  is still in a restricted tier, `/publish` returns a clear "not yet enabled" state and the copy
  button remains the workflow. **Phase 4 is designed to degrade gracefully, never to fall back to
  automation.**

---

## 8. Environments, config, deploy

`.env.example` (backend) — full list:

```ini
ENVIRONMENT=dev                     # dev|staging|prod
APP_BASE_URL=http://localhost:5173
API_BASE_URL=http://localhost:8000
ALLOWED_ORIGINS=http://localhost:5173
DATABASE_URL=sqlite+pysqlite:///./dev.db
SESSION_TTL_DAYS=30
SESSION_ABSOLUTE_TTL_DAYS=90
ENCRYPTION_KEY=                     # base64 32-byte Fernet key (generate: see docs)
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
LINKEDIN_REDIRECT_URI=
LINKEDIN_SCOPES=openid profile email w_member_social
LINKEDIN_API_VERSION=202611
# AI is BYO-key only. The deployment has no key and cannot pay for inference.
AI_PROVIDER=none                    # none|anthropic|openai_compatible|groq|gemini|openrouter
AI_BASE_URL=                        # optional; presets supply a default
MODEL_FAST=                         # empty until an operator/user picks a model
MODEL_QUALITY=
RATE_LIMIT_STORAGE=memory           # memory|redis
REDIS_URL=
DEMO_ENABLED=false                  # flips on in Phase 5
PUBLISH_ENABLED=false               # flips after LinkedIn review
CLEANUP_TOKEN=                      # bearer for the scheduled cleanup endpoint
SENTRY_DSN=                         # optional, PII-scrubbed
```

Frontend: only `VITE_API_BASE_URL` — **no secrets in the SPA, ever**.

Deploy (all free tiers, no card):

- **API + SPA**: one Render **free** web service running the Docker image, `SERVE_SPA=true`.
  Free plan: 0.1 CPU / 512 MB, spins down after 15 min idle, ~1 min cold start, 750
  instance-hours/month, **ephemeral filesystem** (so SQLite is never used in production).
- **Database**: **Neon free** Postgres (permanent free tier: 100 CU-hours/project/month, 1 GB
  storage, 5 GB egress, scale-to-zero after 5 min, resumes in a few hundred ms). Render's own free
  Postgres is rejected because free databases expire after 30 days. Supabase free (500 MB) is the
  documented alternative but pauses after one week of inactivity.
- **No custom domain** in v1; the `*.onrender.com` subdomain is the app origin, which is what makes
  the `SameSite=Lax` cookie work without a proxy.
- **Cold start**: the first request after idle waits ~1 min. The SPA shows a "waking the server"
  loading state after a short delay instead of an error. Documented in `README.md`.

CI (`.github/workflows/ci.yml`), runs on every PR:
1. `ruff check` + `ruff format --check` + `mypy --strict`
2. `pytest` on SQLite **and** on a Postgres 17 service container, coverage ≥ 85 %
3. `alembic upgrade head` + `alembic check` (no drift) against Postgres
4. frontend `tsc --noEmit`, `vitest run`, `vite build`
5. `docker build` + boot the image and curl `/healthz` and `/api/v1/config`
6. `pip-audit`, `npm audit --audit-level=high`, `gitleaks`

---

## 9. Deliberate non-goals (v1)

- No email sending / reminder emails (in-app only; provider would add PII + cost). Revisit later.
- No LinkedIn messaging API, no InMail, no invitations — even though some are "official", they
  invite automation abuse and violate the human-in-the-loop promise.
- No team/org accounts, no billing (free app).
- No images in published posts (text-only first).
- No browser extension.
- No mobile native app — PWA only.

---

## 10. Phase 0 acceptance checklist

- [x] Folder structure approved (§1)
- [x] Schema approved, including the composite-FK tenancy design (§2)
- [x] API surface approved (§4), including the two-gate publish flow
- [x] AI layer approved: provider-agnostic, BYO key only, env-driven model IDs, no app-funded quota (§5, §11)
- [x] LinkedIn products/scopes approved (§7)
- [x] Skills plan included and each skill read first (§13)
- [x] Open decisions resolved (§11)
- [x] Live-doc verification completed and differences logged (§12)
- [x] $0 cost constraint and verified free tiers recorded (§15)
- [x] Quality requirements mapped to the phase that owns each one (§16)

---

## 11. Decisions (resolved 2026-12-04)

| # | Decision | Resolution |
|---|---|---|
| 1 | ORM | **SQLAlchemy 2.0 typed ORM + Pydantic v2** (approved) |
| 2 | AI funding | **No app-funded quota.** BYO key only; `AI_PROVIDER=none` by default. Model IDs come from `MODEL_FAST`/`MODEL_QUALITY` env, empty until configured. `Settings` has no `*_api_key` field and a test enforces it. |
| 3 | Demo mode | **Ephemeral seeded tenant per visitor**, 24 h TTL, **plus per-IP rate limit on tenant creation** (3/hour/IP, 10/day/IP). Off by default until Phase 5. |
| 4 | Hosting | **Render free web service** (Docker, SPA + API same origin) + **Neon free Postgres**. No paid tier, no card. |
| 5 | Share on LinkedIn | **Request now** so approval is pending by Phase 4 |
| 6 | Reminders | **In-app only** in v1 |
| 7 | Domain | **None in v1** — free hosted subdomains (`*.onrender.com`) only |
| 8 | SPA/API origin | **Same origin by default**: one Docker image on Render serves the built SPA from FastAPI. Reason: a `SameSite=Lax` cookie is never sent on a cross-site `fetch`, so a SPA on `*.vercel.app` calling `*.onrender.com` cannot authenticate. Splitting is still supported via the `/api` rewrite in `infra/vercel.json`, but then the LinkedIn redirect URI must be the **web** origin (the state cookie lives there). |
| 9 | Cost ceiling | **$0, hard.** No paid services, no email provider, no custom domain, no operator AI key. See §15. |
| 10 | Cold start | Accepted as a property of the free tier; documented and covered by a loading state in the SPA. |
| 11 | Background jobs | No always-on worker. Cleanup runs from a **GitHub Actions schedule** calling a token-protected endpoint, because Render free has no cron/one-off jobs. |
| 12 | OAuth state cookie | `__Host-` prefix in production, root path, server-side single-use intent; cleared on every callback exit. |
| 13 | Provider rate limits | Surfaced as `provider_rate_limited` with the provider name and reset window, never hidden behind a generic error. |

### Added constraints (approved)

- **Build routes per phase.** No ~55-route scaffold upfront. Phase 1 ships only: `healthz`,
  `readyz`, `config`, `auth/linkedin/authorize`, `auth/linkedin/callback`, `auth/logout`,
  `auth/me`. Every later phase adds its own routes with tests.
- **Delete-account UI** requires typing `DELETE` in a confirmation field (server also requires the
  exact phrase; the UI gate is not the security control).
- **LinkedIn specifics must be re-verified in Phase 1** against live docs, with differences noted
  (see §12 verification log).
- **Skills plan** is mandatory (§13).

## 12. Documentation verification log (2026-12-04)

Checked against `learn.microsoft.com/linkedin` and `platform.claude.com/docs`:

| Claim in the draft | Verified reality | Action taken |
|---|---|---|
| PKCE (S256) supported | Not in LinkedIn's OAuth doc or OIDC discovery doc | **Removed from v1**; state-only |
| Token lifetime ~60 days | Confirmed `expires_in: 5184000` | Store `token_expires_at` |
| Auth code lifetime | **30 minutes**, single-use (was not stated) | Exchange immediately, no retry loops |
| Redirect URI rules | HTTPS, absolute, no params, no fragment | §7.3 corrected |
| Refresh token available | Response schema includes it, but **programmatic refresh is partner-only** | No refresh flow; reconnect prompt |
| `LinkedIn-Version` | Mandatory, `YYYYMM`; latest moniker **2026-11** | Default `202611`, quarterly bump |
| Post success shape | `201` + **`x-restli-id` header** | Persist header value as URN |
| Model `claude-sonnet-4-5` | **Retired** | Use `claude-sonnet-5-5` |
| Model `claude-haiku-4-5` | Exists but superseded | Use `claude-haiku-5-5` |
| OIDC `email` always present | **Optional** | Schema tolerates absence |
| OIDC verifies identity | LinkedIn explicitly says it does **not** | No "verified" claims in UI/copy |

## 13. Skills plan

Each skill below was located and read before this table was written. Hard Rules in the project
brief override every skill; where a skill could conflict, the conflict and the restriction are
stated explicitly.

| Skill | What it actually does (from its own docs) | Applies to | Why / restriction |
|---|---|---|---|
| **ponytail** (`~/.claude/skills/ponytail`) | "Lazy senior dev" discipline: smallest complete change, YAGNI, no speculative abstraction, one test for non-trivial logic, `shortcut:` comments for known limits. Levels lite/full/ultra. | **Every phase**, every code change | Directly enforces the approved "build only the routes each phase needs" rule. Keeps Phase 1 to 7 routes, not 55. Does **not** cut validation, security, accessibility or tests. |
| **gold-fish-model** → EGM family (`egm-lite`, `egm-review`, `egm-brainstorm`, …) | Elephant–Goldfish Model: a high-context builder drafts, then a **fresh-context "Goldfish" reviewer** attacks the artifact. `egm-lite` = 5-step rapid loop (checklist → spec review → exec → diff review); `egm-review` = 5-stage design-doc review with reviewer personas. | **Phase 0** (this doc), **end of every phase** (fresh-context review of the diff), Phase 3 prompt design | Used in **lite form**: one fresh-context reviewer subagent per phase against the diff + acceptance checklist. Full 5-stage `egm-review` pipeline is heavyweight for a solo build and would slow the approval cadence; available on request. Reviewers get code only — never secrets, never real contact data. |
| **ecc** (Everything Claude Code, `~/.claude/plugins/marketplaces/ecc`) | Agent harness OS: 300+ skills, ~70 specialist subagents, commands, hooks, rules. Relevant agents here: `fastapi-reviewer`, `python-reviewer`, `code-reviewer`, `security-reviewer`, `tdd-guide`, `planner`, `doc-updater`, `e2e-runner`. | Phase 1 (`fastapi-reviewer`, `python-reviewer`), Phase 2–4 (`code-reviewer`, `tdd-guide`), Phase 5 (`security-reviewer`), Phase 6 (`doc-updater`, `e2e-runner`) | Specialist review at each phase gate. Used selectively — loading all 314 skills would blow the context budget and contradict ponytail. **No ECC skill is used for LinkedIn data collection or outreach automation.** |
| **agent-reach** (`~/.claude/skills/agent-reach`) | Read-only multi-platform reader (`agent-reach <channel> <action>`), one-line JSON. Channels include github, youtube, reddit, x, web — and **linkedin** (`jobs`, `read`) plus a `login linkedin` browser flow. | **Not applicable to this product.** Permitted only for public **documentation** research via its `web` channel if built-in search fails. | ⚠️ **Flagged:** its `linkedin` channel drives a logged-in browser to read LinkedIn pages. That is exactly the scraping/browser-automation the Hard Rules forbid. **Never used on LinkedIn, never logged in, never pointed at member profiles.** ToS-safe alternative used instead: LinkedIn's official developer docs (Microsoft Learn), `Connections.csv` the user exports themselves, and text the user pastes. |
| **rea** | **Could not be resolved.** No skill, plugin, or directory by that name exists in `~/.claude/skills`, `~/.agents/skills`, `~/.config/opencode/skills`, or the ECC marketplace. | Unknown | Please confirm the name or install location. Not blocking Phase 1. |

**Secrets rule for all skills:** no API keys, session tokens, `.env` values, or real
`Connections.csv` contents are ever passed to a skill's config, memory, subagent prompt, or logs.
Tests and demos use synthetic fixtures only.

## 14. Phase 1 scope (locked)

In: repo scaffold, `pyproject.toml` + pinned deps, settings with fail-fast validation, SQLAlchemy
base + `User`/`Session`/`OAuthCredential` tables, Alembic initial migration, Fernet crypto helper,
session issue/verify/rotate, CSRF token, LinkedIn authorize/callback/logout/me, `/healthz`,
`/readyz`, `/config`, security headers, CORS allowlist, structured logging with redaction,
pytest suite (unit + integration with a mocked LinkedIn), Dockerfile, `render.yaml`,
`docker-compose.yml`, CI workflow, minimal React shell with landing/login/dashboard placeholders,
`.env.example`, `docs/LINKEDIN-SETUP.md`.

Out: connections, jobs, AI, publishing, PWA, demo mode, export/delete (each gets its own phase).

### Phase 1 outcome (2026-12-04)

Built exactly the scope above, plus the additions the deploy and the two end-of-phase reviews
required:

- `SERVE_SPA` / `FRONTEND_DIST` so the Docker image serves the SPA on the API origin (decision 8),
  with a CSP for the SPA shell and 404s for API typos and missing assets instead of HTML 200s.
- `psycopg[binary]` and provider-URL normalisation (`postgres://` → `postgresql+psycopg://`) in both
  the app engine and `alembic/env.py`, because Render hands out the legacy scheme and Alembic
  would otherwise pick an uninstalled driver.
- A migration-drift test (`alembic check`) plus a real `alembic upgrade head` step against Postgres
  in CI, and a Docker build + boot smoke test.
- `TEST_DATABASE_URL` support, so the same suite runs against SQLite locally and Postgres in CI.
- SQLite `PRAGMA foreign_keys=ON`, so cascade deletes behave like Postgres in dev and CI.
- `__Host-` OAuth state cookie, purpose-derived keys (HKDF), byte-safe digest comparison,
  error-code allowlist, and a redirect (not raw JSON) for every callback failure.
- Single-transaction login (user + credential + session), verified-email-only storage, and a
  session-cookie lifetime tied to the absolute cap so sliding expiry actually slides.
- Redaction of provider key prefixes and JSON-shaped secrets; idempotent logging setup.
- Config-accurate privacy page (publishing/AI paragraphs only appear when enabled).

Verified: **181 backend tests, 94% branch coverage**, `mypy --strict` clean, ruff clean,
**15 frontend tests**, `tsc` clean, production build 88 kB gzipped, and a live smoke test of the
single-origin image (SPA, deep links, `/healthz`, `/config`, 401 on `/auth/me`).


---

## 15. The $0 cost constraint

The whole project must run without spending money. That is a design constraint, not a nice-to-have,
so it changes what the software is allowed to do.

**What is removed**

- No app-funded AI quota. There is no operator API key setting at all; a test
  (`test_there_is_no_operator_ai_key_setting`) fails if one is ever added. The deployment cannot pay
  for inference even by accident.
- No paid email provider. Reminders are in-app only.
- No custom domain. The free `*.onrender.com` subdomain is the app origin.
- No paid background worker. Cleanup runs from GitHub Actions against a token-protected endpoint.

**Verified free tiers (checked 2026-12-04 against official docs)**

| Service | Free tier | Limits that matter here |
|---|---|---|
| Render web service | 0.1 CPU, 512 MB, 750 instance-hours/month, ephemeral disk | Spins down after 15 min idle; ~1 min cold start; **no cron/one-off jobs**; SQLite is unsafe |
| Neon Postgres | Permanent free project | 100 CU-hours/project/month, 1 GB storage, 5 GB egress, scale-to-zero after 5 min, resumes in a few hundred ms |
| Supabase Postgres (alt) | 500 MB, 2 projects | Pauses after 1 week of inactivity |
| Groq | Free API tier | e.g. `openai/gpt-oss-120b` at 30 RPM / 1K RPD / 8K TPM / 200K TPD; `429` + `retry-after` |
| OpenRouter | `:free` models | 20 RPM, 50 RPD under 10 credits purchased / 1000 RPD at ≥10 credits |
| Gemini | Free tier | Limits vary per model, shown in AI Studio; `429 RESOURCE_EXHAUSTED` |

**Why Neon and not Render Postgres:** Render's free Postgres expires after 30 days, which would
silently destroy the app's data. Neon's free tier does not expire.

**Cold-start behaviour:** a sleeping Render instance takes ~1 minute to answer the first request.
The SPA treats a slow first response as "waking the server", shows a loading state, and retries;
it does not show a hard failure. This is documented in `README.md` and in the privacy/deploy notes.

---

## 16. Quality requirements by phase

Each requirement is built in the phase that owns the module, with tests in the same phase. None are
deferred to a later "polish" pass.

| Requirement | Phase | Test that proves it |
|---|---|---|
| Job assistant uses only the stored profile; unsupported JD requirements become explicit gaps | 3 | profile without a required skill → output contains a gap, never a claim |
| "Reach out this week" reasons come from stored data, not AI guesses | 4 | recommendation reason matches `last_contacted` / tags / notes deterministically |
| Connection notes: 3 variants with distinct labeled angles, ≤300 chars, near-duplicates rejected | 4 | 3 labeled variants, length assertion, similarity rejection |
| Content Studio: multiple editable voice profiles per user; drafts record which profile was used | 4 | create/edit/delete; draft row stores `voice_profile_id` |
| Publishing: rendered preview + character count before the intent token; never publish without confirm | 5 | publish blocked without preview/intent; char count shown |
| API keys encrypted at rest, never returned or exposed in frontend | 3 | response/log scan for key patterns fails the test if found |
| Rate limiting per phase: auth, import, AI, global (real 429 test) | 3 | integration test that triggers 429, UI handles it |
| CSV: strict type/size/columns/row-cap validation + "delete this import" cascade | 2 | malformed files rejected; deleting an import removes its connections/notes |
| Privacy: full cascading deletion + documented retention, enforced by a cleanup job | 5 | delete account removes every row; cleanup job removes expired data |

**Retention policy (published on `/privacy` and enforced by the cleanup job):**

- Raw CSV uploads are discarded as soon as they are parsed into structured rows.
- AI usage events are kept for **30 days**, then deleted.
- Demo tenants are deleted after **24 hours**.
- Audit events are trimmed on a schedule (90 days).
- Sessions expire after 30 days of inactivity, never beyond 90 days.

The cleanup job is a GitHub Actions scheduled workflow that calls
`POST /api/v1/ops/cleanup` with `CLEANUP_TOKEN`. It fits the free tier because it runs outside the
web service and does bounded batches. It is built in Phase 5 with the rest of the privacy surface.

---

## Appendix A — `Connections.csv` handling notes

LinkedIn's export ZIP contains `Connections.csv` that frequently begins with 2–3 "Notes:" lines
before the real header, e.g.:

```
Notes:
"When exporting your connection data, you may notice that some of the fields are empty."

First Name,Last Name,URL,Email Address,Company,Position,Connected On
Jane,Doe,https://www.linkedin.com/in/janedoe,,Acme,Product Manager,12 Mar 2021
```

Parser rules:
- Detect and skip the preamble (read until a line whose first cell is `First Name`).
- Required columns: `First Name`, `Last Name`. Optional: `URL`, `Email Address`, `Company`,
  `Position`, `Connected On` (formats `DD Mon YYYY` and `M/D/YY`).
- Reject on: missing first/last name column, > 5 000 data rows, > 2 MB, non-UTF-8 (try `utf-8-sig`
  then `cp1252` then fail with a friendly message).
- `URL` is often blank — dedupe falls back to `name+company` hash; report duplicates in the summary
  rather than silently dropping.
- Nothing is persisted except normalised rows; the raw file is discarded after parsing.

## Appendix B — Account deletion procedure

```
DELETE /api/v1/account {confirm_phrase: "DELETE"}
1. Best-effort POST https://www.linkedin.com/oauth/v2/revoke (invalidates the token)   [non-blocking]
2. DELETE FROM users WHERE id = :id   → cascade removes every tenant row
3. Delete Redis limiter buckets keyed by user  (or no-op in memory mode)
4. Clear the session cookie + all sessions for that user
5. Return 204; log an audit_events row *without* user_id (hashed reminder only)
```
Export is offered (not forced) before deletion. A 30-day grace period is deliberately **not**
implemented: "delete" must mean deleted, and PII retention is the bigger risk.
