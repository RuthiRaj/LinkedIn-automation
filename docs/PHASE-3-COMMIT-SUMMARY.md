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
  clean, `pytest` **290 passed**, coverage **93.30%** (gate 85%).
- Frontend: `tsc --noEmit` clean, `npm test` **49 passed**, `npm run build`
  succeeds, `npm audit --audit-level=high` reports 0 vulnerabilities.
- Bundle: `index-*.js` **354.44 kB / 102.43 kB gzip**, CSS **30.18 kB /
  6.26 kB gzip**.
- Screenshots: 12 pages × 375 / 768 / 1280 px, light mode, fake demo data in
  `docs/screenshots/`.
- axe: no serious or critical violations on any page (12 checked).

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
- CI status for the commit carrying this phase is reported in the phase
  summary, not here.
