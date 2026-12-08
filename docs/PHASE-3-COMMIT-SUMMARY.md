# Phase 3 Implementation Summary

Status: **awaiting owner approval**. This file records what shipped and what
remains open. Phase 4 has not started.

## Shipped

### 1. Rate limiting

- `backend/app/services/rate_limiter.py` — in-memory limiter stored on
  `app.state.rate_limiter`, so tests can swap in a fresh instance.
- Buckets: auth start 10/hour/IP, CSV import 3/hour/IP, AI generation 10/min
  and 60/hour per user, AI generation 30/min/IP, global 300/min/IP.
- `429` responses carry `Retry-After` and an RFC 7807 body.
- Unit tests plus a real 429 integration test on the AI generation route.
- The UI shows "Taking a short break" with retry guidance for `429`.

### 2. AI provider layer

- `backend/app/services/ai.py` — provider-agnostic client; `AI_PROVIDER`
  selects `none` (default), `anthropic`, `openai_compatible`, `groq`, `gemini`
  or `openrouter`; preset base URLs; `MODEL_FAST` / `MODEL_QUALITY` from env.
- Byo key encrypted at rest with Fernet / MultiFernet (`ai_credentials`,
  `key_hint` only). The raw key is write-only and never returned.
- `ai_usage_events` records provider, feature, model, token counts, latency and
  status. Prompts and responses are not stored.
- Tests scan API responses and logs for key patterns.

### 3. Job Tracker

- Models: `jobs`, `job_artifacts`, `user_profiles` with composite tenancy.
- Kanban states: `saved`, `applied`, `interview`, `offer`, `rejected`.
- Job description extraction fills role, company, location, employment type,
  skills, seniority, years, comp hints and keywords.
- Generation draws only from the stored profile. Unsupported requirements are
  returned as explicit `gaps`, never claimed as experience.
- Artifacts are versioned rows, not overwritten.
- Tenancy matrix covers job get/patch/delete, artifact list/generate/get.

### 4. Frontend (Phase 3 UI)

- `/app/jobs` kanban with create form (paste JD + extract), status moves and a
  typed-confirmation delete.
- `/app/jobs/:jobId` JD editor, re-extract, draft generation by type, versioned
  drafts with Copy buttons and a visible gaps section. No send button exists.
- `/app/profile` editor for summary, skills, experience, education,
  achievements and links.
- `/app/settings` provider summary, write-only key entry (replace with typed
  confirmation for removal) and recent AI usage.
- Routes come only from `docs/API.md`; the SPA never calls LinkedIn and never
  holds or displays a secret.

## Verification

- Backend: `ruff check` clean, `ruff format --check` clean, `mypy app tests`
  clean, `pytest` **310 passed**, coverage **94%** (gate 85%).
- Frontend: `tsc --noEmit` clean, `npm test` **49 passed**, `npm run build`
  succeeds, `npm audit --audit-level=high` reports 0 vulnerabilities.
- Bundle: `index-*.js` **354.39 kB / 102.41 kB gzip**, CSS **30.06 kB /
  6.23 kB gzip**.
- Screenshots: 12 pages × 375 / 768 / 1280 px, light mode, fake demo data in
  `docs/screenshots/`.
- axe: no serious or critical violations on any page (12 checked).
- CI: all six jobs (secret scan, commit authorship, docker image, backend
  (postgres), backend (sqlite), frontend) run on the correction-pass commit;
  the run URL and per-job statuses are in the phase report.

## Correction pass (owner review)

Nine fixes were applied on top of the original Phase 3 commit, each with tests:

1. Gap skills no longer appear in generated prose. A missing skill appears only
   in the separate `gaps` field; a hard test asserts the skill token is absent
   from cover-letter and resume-bullet content.
2. `GET /ai/credential` now uses a metadata-only lookup
   (`get_ai_credential_metadata`) and never decrypts the key. Decryption stays
   inside `get_ai_credential`, reserved for the future provider call site.
3. The rate limiter prunes idle bucket keys (per-read drop plus a stale sweep at
   most once a minute) and uses `time.monotonic()`. The single-worker assumption
   is documented in the module, README and `docs/API.md`.
4. The Dockerfile and README document why `FORWARDED_ALLOW_IPS=*` is safe on
   Render (the container is reachable only through the platform proxy) and when
   to pin it to proxy CIDRs instead.
5. The content key-leak scanner covers `gsk_` (Groq), `AIza` (Gemini) and
   `sk-or-v1-` (OpenRouter), with a parametrized test.
6. Input bounds: `jd_text` ≤ 50,000 characters, `summary` ≤ 10,000, each
   skill/achievement ≤ 100, and each profile list ≤ 100 items; oversized input
   returns `422` with tests.
7. `POST /jobs/reorder` and artifact `profile_id` are typed as UUIDs, so
   malformed values return `422` instead of `500`, with tests.
8. A tenancy test proves that user B reordering user A's job ids changes
   nothing.
9. Log redaction covers generic `sk-` keys. An end-to-end test drives an error
   in an AI route, captures the app's configured handler stream, and proves the
   emitted line never contains the key.

## Deviations from the Phase 3 scope document

These were implemented differently, and the API documents the shipped shape:

- Job listing is offset-paginated (`total` + `items`, optional `status`)
  instead of cursor-paginated.
- Kanban moves use `POST /jobs/reorder` with a bare id array instead of
  `POST /jobs/{id}/move`.
- Generation uses `POST /jobs/{id}/artifacts` with `type` instead of
  `POST /jobs/{id}/generate`.
- There is no saved-less extraction preview route; `extract: true` runs on
  create/update.

## Open flags

- Redis-backed limiter for production is deferred; only the in-memory limiter
  ships in Phase 3.
- The Playwright 429 UI end-to-end test is not written; the UI state is covered
  by component tests and the API 429 by integration tests.
- The `security-reviewer` and `code-reviewer` subagents did not run (usage
  limits). A written security self-review of the Phase 3 diff was performed
  instead; findings are in the phase verification report.
