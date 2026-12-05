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

## Future phases

Routes for jobs, AI drafting, content and publishing are **not** part of the
API yet. They are added here as each phase lands, and the SPA may not call a
route that is not on this page.
