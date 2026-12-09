# API reference

The SPA may call **only** the routes on this page. It never calls LinkedIn
directly and never handles a secret. Every response body is JSON unless stated
otherwise.

## Conventions

- **Base path**: `/api/v1`. Health probes live outside it (`/healthz`, `/readyz`).
- **Auth**: an `HttpOnly` session cookie, set by the OAuth callback. The SPA
  sends `credentials: "include"` on every call.
- **CSRF**: every mutating request (`POST`/`PUT`/`PATCH`/`DELETE`) must echo the
  `csrf_token` from `GET /auth/me` in the `X-CSRF-Token` header. A missing or
  wrong token is `403 csrf_failed`.
- **Errors**: RFC 9457 `application/problem+json` with a stable `title` code:
  `{"type": "about:blank", "title": "not_found", "status": 404, "detail": "…"}`.
- **Tenancy**: every row route resolves through a composite-tenant lookup.
  Another member's row — or one that does not exist — is always `404 not_found`,
  never `403`.
- **Dates** are ISO `YYYY-MM-DD`; timestamps are ISO 8601 UTC.

## Status

| Method | Path       | Purpose                                        |
| ------ | ---------- | ---------------------------------------------- |
| GET    | `/healthz` | Liveness. `{"status": "ok"}`                   |
| GET    | `/readyz`  | Readiness: DB reachable, migrations applied.   |

## Config

| Method | Path             | Purpose                                                |
| ------ | ---------------- | ------------------------------------------------------ |
| GET    | `/api/v1/config` | Public runtime flags: `environment`, `demo_enabled`, `publish_enabled`, `ai_enabled`, `linkedin_configured`. No secrets. |

## Auth (LinkedIn OpenID Connect)

| Method | Path                               | Purpose                                                                 |
| ------ | ---------------------------------- | ----------------------------------------------------------------------- |
| GET    | `/api/v1/auth/linkedin/authorize`  | 302 to LinkedIn's consent screen. Sets a short-lived `state` cookie.    |
| GET    | `/api/v1/auth/linkedin/callback`   | OAuth callback. Validates state, exchanges the code, starts the session, 302 to `/app`. On failure 302 to `/login?error=<code>`. |
| GET    | `/api/v1/auth/me`                  | Current user + `csrf_token` + `linkedin_connected`.                     |
| POST   | `/api/v1/auth/logout`              | Revoke the session. CSRF required. `204`.                               |

Login error codes: `access_denied`, `invalid_request`, `invalid_scope`,
`server_error`, `temporarily_unavailable`, `unauthorized_client`,
`unsupported_response_type`, `user_cancelled_login`, `user_cancelled_authorize`,
`invalid_state`, `missing_code`, `linkedin_unavailable`, `linkedin_bad_response`,
`linkedin_code_rejected`, `linkedin_token_rejected`, `account_conflict`,
`login_failed`. The `linkedin_token_rejected` / `linkedin_unavailable` codes on
`/auth/me` are what the "Reconnect LinkedIn" prompt reacts to.

## Network CRM

### Imports

Upload the `Connections.csv` file LinkedIn lets a member download themselves.
Raw bytes are parsed and discarded; only counts and reason codes are stored.

| Method | Path                  | Purpose                                                        |
| ------ | --------------------- | -------------------------------------------------------------- |
| POST   | `/api/v1/connections/import` | Multipart `file` field. CSRF required. `201 ImportOut`. |
| GET    | `/api/v1/imports`     | Last 100 imports, newest first. `ImportOut[]`.                 |
| DELETE | `/api/v1/imports/{import_id}` | Delete one import **and every connection it created**. CSRF required. `204`. |

`ImportOut`:

```json
{
  "id": "uuid",
  "filename": "Connections.csv",
  "byte_size": 81234,
  "total_rows": 400,
  "imported_count": 395,
  "duplicate_count": 4,
  "skipped_count": 1,
  "errors": [{"row": "12", "reason": "missing_name"}],
  "warning_count": 3,
  "created_at": "2026-12-04T12:00:00Z"
}
```

Import failure codes (whole-file, before any row is written):
`invalid_file_type` (415), `import_too_large` (413), `empty_file` (422),
`invalid_encoding` (422), `invalid_csv` (422), `too_many_rows` (422).

### Connections

| Method | Path                            | Purpose                                                                 |
| ------ | ------------------------------- | ----------------------------------------------------------------------- |
| GET    | `/api/v1/connections`           | Cursor-paginated list. `ConnectionListOut`.                              |
| GET    | `/api/v1/connections/follow-ups`| Deterministic follow-up suggestions. `FollowUpListOut`. Declared before `/{connection_id}`. |
| GET    | `/api/v1/connections/{connection_id}` | One connection with its notes. `ConnectionDetailOut`.             |
| PATCH  | `/api/v1/connections/{connection_id}` | Update `last_contacted_on`, `next_follow_up_on`, `follow_up_note`, `status`. CSRF. |
| DELETE | `/api/v1/connections/{connection_id}` | Delete the connection (notes and tags cascade). CSRF. `204`.      |
| GET    | `/api/v1/connections/{connection_id}/notes` | `NoteOut[]`, oldest first.                                  |
| POST   | `/api/v1/connections/{connection_id}/notes` | Append a note. CSRF. `201 NoteOut`.                         |
| PUT    | `/api/v1/connections/{connection_id}/tags`  | Replace the tag set. Body `{"tag_ids": [uuid]}`. CSRF. `TagOut[]`. |

`GET /connections` query parameters:

| Name     | Values                                             | Default   |
| -------- | -------------------------------------------------- | --------- |
| `q`      | free text, matches name, company, position         | —         |
| `tag`    | tag name (case-insensitive)                        | —         |
| `status` | `active`, `archived`, `all`                        | `active`  |
| `sort`   | `name`, `company`, `last_contacted`, `next_follow_up` | `name` |
| `limit`  | 1–100                                              | `25`      |
| `cursor` | opaque cursor from `next_cursor`                   | —         |

```json
{
  "items": [ConnectionOut],
  "next_cursor": "eyJ2IjpbXX0"
}
```

`ConnectionOut`: `id`, `first_name`, `last_name`, `company`, `position`,
`linkedin_url`, `email`, `connected_on`, `status`, `last_contacted_on`,
`next_follow_up_on`, `follow_up_note`, `tags: TagOut[]`.
`ConnectionDetailOut` adds `notes: NoteOut[]` (`id`, `body`, `created_at`).
`NoteCreate`: `body` (1–2000 chars).

`GET /connections/follow-ups` query parameters: `window` — `this_week`
(default), `next_7_days`, `overdue` — and `limit` (1–50, default 20).

```json
{
  "window": "this_week",
  "items": [
    {
      "connection": ConnectionOut,
      "reasons": [{"code": "follow_up_overdue", "detail": "2026-11-30", "days": 4}]
    }
  ]
}
```

Reason codes are computed from stored fields only — never a model:
`follow_up_overdue` (`days` set), `follow_up_due` (`detail` = due date),
`never_contacted`, `stale_contact` (`days` ≥ 90), `tagged` (`detail` = tag
names), `note` (`detail` = the follow-up note), `in_window`.

### Tags

| Method | Path                  | Purpose                                                       |
| ------ | --------------------- | ------------------------------------------------------------- |
| GET    | `/api/v1/tags`        | All tags, A→Z. `TagOut[]`.                                    |
| POST   | `/api/v1/tags`        | Create. Body `{"name", "color"?}` (`color` is `#rrggbb`). CSRF. `201`. `409 tag_exists` on a duplicate. |
| PATCH  | `/api/v1/tags/{tag_id}` | Rename / recolor. CSRF. `409 tag_exists` on a conflict.     |
| DELETE | `/api/v1/tags/{tag_id}` | Remove the tag everywhere. CSRF. `204`.                     |

`TagOut`: `id`, `name`, `color`.

## Job Tracker

### Jobs

| Method | Path | Purpose |
| ------ | ---- | ------- |
| POST | `/api/v1/jobs` | Create a job application. CSRF required. `201 JobOut`. |
| GET | `/api/v1/jobs` | Paginated list with optional `status` filter. `PaginatedJobs`. |
| GET | `/api/v1/jobs/{job_id}` | Get job with artifacts. `JobDetailOut`. |
| PATCH | `/api/v1/jobs/{job_id}` | Update fields. `extract: true` re-extracts skills from JD. CSRF. |
| DELETE | `/api/v1/jobs/{job_id}` | Delete job (and artifacts). CSRF. `204`. |
| POST | `/api/v1/jobs/reorder` | Reorder jobs. Body is a bare JSON array of UUID job ids. A non-UUID value returns `422`. CSRF. `204`. |

`JobCreate`: `role_title`, `company`, `location`, `employment_type`, `jd_text`, `status`, `extract`.

Field limits (oversized input returns `422`): `jd_text` ≤ 50,000 characters, `role_title`/`company`/`location` ≤ 256, `employment_type` ≤ 32.

`JobOut`: `id`, `role_title`, `company`, `location`, `status`, `skills`, `seniority`, `years`, `comp_hints`, `keywords`, `created_at`, `updated_at`.

### Artifacts

Generated from job profiles. Phase 4A uses the member's own AI provider to draft, with the Phase 3 template path as a fallback when AI is off, unavailable, rate-limited, or has no stored key. A requested skill missing from the member's profile appears **only** in the separate `gaps`/`gaps_detected` fields; it is never asserted as experience or learning in `content`. After every AI generation the draft is claim-checked against the stored profile: an unsupported skill, employer, title, or metric is rejected, the draft is not persisted, and the request returns `502 ai_output_rejected`.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| POST | `/api/v1/jobs/{job_id}/artifacts` | Generate artifact (`type: cover_letter \| resume_bullets \| interview_prep`). `profile_id` is an optional UUID; a non-UUID value returns `422`. CSRF + rate limit. `201 JobArtifactOut`. |
| GET | `/api/v1/jobs/{job_id}/artifacts` | List artifacts for a job. `PaginatedArtifacts`. |
| GET | `/api/v1/jobs/artifacts/{artifact_id}` | Get specific artifact. `JobArtifactOut`. |

`JobArtifactOut`: `id`, `job_id`, `kind`, `type`, `content`, `gaps`, `gaps_detected`, `generation_metadata`, `version`, `created_at`.

### Profile

| Method | Path | Purpose |
| ------ | ---- | ------- |
| POST | `/api/v1/profile` | Create user profile. CSRF. `201 UserProfileOut`. |
| GET | `/api/v1/profile` | Get user profile (or create default if missing). |
| PATCH | `/api/v1/profile` | Update profile fields. CSRF. |

`UserProfileOut`: `id`, `summary`, `skills`, `experience`, `education`, `achievements`, `linkedin_url`, `portfolio_url`, `created_at`, `updated_at`.

Field limits (oversized input returns `422`): `summary` ≤ 10,000 characters, each skill/achievement ≤ 100 characters, and each list (`skills`, `experience`, `education`, `achievements`) ≤ 100 items.

## Outreach Drafter (Phase 4A)

Paste a person's about/profile text plus a goal. The AI returns exactly three connection notes, one per angle — `shared_context`, `specific_compliment`, `direct_ask` — plus a three-step follow-up sequence. Validation happens in code before anything is stored: each note must be at most 300 characters, the three notes must not be near-duplicates, and every skill, employer, title, or metric must appear in the pasted text or the member's stored profile. A failed check is retried once, then returns `502 ai_output_rejected` and nothing is saved. The UI offers Copy only; the app never sends a message.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| POST | `/api/v1/outreach` | Generate notes and follow-ups. Body `{person_name?: string, target_text: string, goal?: string}`. CSRF + AI rate limits. `201 OutreachOut`. |
| GET | `/api/v1/outreach` | List the member's drafts, newest first. `limit`/`offset` query params. `PaginatedOutreach`. |
| GET | `/api/v1/outreach/{outreach_id}` | Get one draft. `404` for another tenant's row. |
| DELETE | `/api/v1/outreach/{outreach_id}` | Delete one draft. CSRF. `204`. `404` for another tenant's row. |

`OutreachOut`: `id`, `person_name`, `target_text`, `goal`, `notes` (each `{angle, text}`), `follow_ups` (each `{step, text}`), `generation_metadata`, `created_at`.

Field limits (oversized input returns `422`): `person_name` ≤ 200 characters, `target_text` ≤ 20,000 characters, `goal` ≤ 500 characters, each note ≤ 300 characters, each follow-up ≤ 1,000 characters.

## AI Provider (Phase 3)

### Credential Management

AI API keys are encrypted at rest using MultiFernet and stored in a `SecretBox`. The raw key is write-only and never returned by any endpoint. Only a 4-character hint is shown.

| Method | Path | Purpose |
| ------ | ---- | ------- |
| PUT | `/api/v1/ai/credential` | Set or rotate API key. CSRF. Returns `AICredentialOut` with hint. |
| GET | `/api/v1/ai/credential` | Get credential metadata (hint only). Reads the row without decrypting the key. |
| DELETE | `/api/v1/ai/credential` | Delete credential. CSRF. `204`. |

`AICredentialOut`: `id`, `key_hint`, `rotated_at`.

### Usage Tracking

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/api/v1/ai/usage` | List usage events (limit/offset). `AIUsageEventOut[]`. |

`AIUsageEventOut`: `id`, `provider`, `feature`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `status`, `error_code`, `created_at`.

### Public Configuration

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/api/v1/ai/config` | Public AI settings (provider, models, base_url). `AIConfigOut`. |

### Calls and failure handling

The provider is OpenAI-compatible Chat Completions: `POST {base_url}/chat/completions` with a Bearer key from the user's encrypted credential. Only the server's configured base URL and model names are used, so a request cannot be redirected elsewhere. The key is decrypted at call time, never logged, and never included in an error message. Each call records an `ai_usage_events` row with provider, feature, model, tokens, latency, status, and an error code.

Failure codes returned to the client: `ai_disabled`, `ai_key_missing`, `ai_timeout`, `ai_rate_limited`, `ai_quota_exceeded`, `ai_auth_failed`, `ai_unavailable`, `ai_bad_response`. Job drafts fall back to the template path for these codes; outreach does not fall back and reports the code. A post-generation claim rejection is always `502 ai_output_rejected`.

## Rate Limiting (Phase 3)

Rate limits apply per bucket. Each bucket keeps its own window.

| Resource | Limit | Scope |
| -------- | ----- | ----- |
| Auth start | 10/hour | IP |
| CSV import | 3/hour | IP |
| AI generation (job drafts, outreach) | 10/min and 60/hour | User |
| AI generation | 30/min | IP |
| Global | 300/min | IP |

Every limit check returns a `429 Too Many Requests` with a `Retry-After`
header (seconds) and an RFC 7807 problem body when exceeded.

The limiter is process-local and uses a monotonic clock; idle buckets are
pruned so memory stays bounded. The free tier runs a single uvicorn worker —
with more workers each keeps its own buckets and the effective limits multiply.
Keep one worker until a shared (Redis) limiter ships.

## Authentication Errors

429 responses include:

- `Retry-After` header with seconds until reset.

## Future phases

Phase 3 covers rate limiting, the AI provider layer and the Job Tracker. The
SPA may call only the routes on this page. Connection-note variants, the
Content Studio, publishing and the remaining hardening work arrive in later
phases.
