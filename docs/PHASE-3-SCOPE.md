# Phase 3 Scope

**Status:** DRAFT — awaiting approval

This document defines Phase 3 scope. Read this file before any ambiguity.

## Phase Order (Updated)

- **Phase 1:** Scaffold, LinkedIn OIDC login, sessions, deploy, CI
- **Phase 2:** Network CRM — CSV import, connections, notes, tags, follow-ups
- **Phase 3:** Rate limiting, AI provider layer, Job Tracker
- **Phase 4:** Outreach Drafter (3 connection-note variants), Content Studio with voice profiles
- **Phase 5:** Publishing, preview + confirm, PWA, privacy page, cascading delete, retention policy, demo mode, security hardening
- **Phase 6:** README, landing page, polish

**NOT in Phase 3:** Connection-note variants, Content Studio, voice profiles, publishing.

---

## Phase 3 Scope (Build only the routes needed)

### 1. Rate Limiting

Rate limiting per the Phase 0 plan (auth, import, AI, global), with tests that exercise the real 429 path and the UI's 429 handling.

**Requirements:**
- Memory-based in-memory limiter for dev (single instance), Redis-based for prod
- Rate limit buckets:
  | Bucket | Limit |
  |---|---|
  | AI generation (per user) | 10/min, 60/hour |
  | AI generation (per IP) | 30/min |
  | CSV import | 3/hour |
  | Auth start | 10/hour/IP |
  | Global | 300 req/min/IP |
- Return `429 Too Many Requests` with `Retry-After` header when limit exceeded
- UI must display a clear "rate limited, please wait" message with retry guidance
- Endpoint: `POST /api/v1/auth/linkedin/authorize` (auth start)

**Tests:**
- Unit test for the rate limiter factory (memory vs Redis)
- Integration test that triggers a real 429 response from the API
- E2E test (Playwright, dev only) that simulates rapid requests and verifies UI handling

### 2. AI Provider Layer

Provider-agnostic interface, BYO key encrypted at rest (MultiFernet), write-only masked key entry in Settings, never returned by any endpoint, model names from env config. Record `ai_usage_events`. Add a test scanning API responses and logs for key patterns.

**Requirements:**
- Provider selection via `AI_PROVIDER` env var: `none` (default), `anthropic`, `openai_compatible`, `groq`, `gemini`, `openrouter`
- Preset defaults supply `AI_BASE_URL` if not provided
- `MODEL_FAST` and `MODEL_QUALITY` env vars specify model IDs per provider
- Validation at startup: if `AI_PROVIDER != none`, verify models are configured
- BYO key: encrypted with Fernet, stored in `ai_credentials` table, write-only (masked entry, never returned)
- MultiFernet for key rotation
- Token counts, latency, feature, provider, status logged to `ai_usage_events`
- No prompts or responses stored

**Tests:**
- Test that verifies API responses and logs don't contain key patterns
- Test for startup validation of provider + model configuration

### 3. Job Tracker

Kanban (Saved, Applied, Interview, Offer, Rejected), stored user profile, paste a job description to extract role/company/skills, tailored resume bullets + cover letter generated **ONLY** from the stored profile. Never invent skills, employers, titles, metrics or dates. Unsupported JD requirements appear as explicit "gaps", shown separately from generated text. Artifact versioning. Tests with a profile lacking a required skill, asserting it is never claimed.

**Requirements:**
- Endpoints:
  - `GET /api/v1/jobs` — list grouped by status with cursor pagination
  - `POST /api/v1/jobs` — accept `jd_text`, option `extract=true` to trigger AI extraction (rate-limited)
  - `POST /api/v1/jobs/extract` — preview extraction without saving
  - `GET /api/v1/jobs/{id}` — get single job
  - `PATCH /api/v1/jobs/{id}` — update job details
  - `DELETE /api/v1/jobs/{id}` — delete job
  - `POST /api/v1/jobs/{id}/move` — kanban reorder (`status`, `before_id?`)
  - `POST /api/v1/jobs/{id}/generate` — generate `{kind: resume_bullets|cover_letter}`; returns artifact
  - `GET /api/v1/jobs/{id}/artifacts` — list versions
- Job Application status enum: `saved`, `applied`, `interview`, `offer`, `rejected`
- Job profile stores user's skills, experience, education, achievements (explicitly entered, not AI-generated)
- JD extraction produces: role_title, company, location, employment_type, skills[], seniority, years, comp_hints, keywords[]
- Generation is from stored profile only — no invented skills, employers, titles, metrics or dates
- Unsupported requirements appear as explicit "gaps" (e.g., "requires Python skill not in your profile")
- Artifacts are versioned (not overwritten); each generation creates a new row
- Tenancy: `jobs` table has `UNIQUE(id, user_id)`, references via composite FK

**Tests:**
- Tenancy-matrix test: user B cannot access user A's job
- Test for profile lacking a required skill → output contains a gap marker, never claims the skill exists

---

## Quality Gates

### Backend
- `ruff check` clean
- `ruff format --check` clean
- `mypy --strict` clean
- `pytest` with coverage ≥ 85%
- `alembic upgrade head` + `alembic check` no drift
- Tests for new routes that exercise the real 429 path

### Frontend (Phase 3 UI updates, if any)
- Playwright screenshots at 375, 768, 1280 px, light mode
- axe checks for accessibility
- Fake/demo data only — never real account content

---

## Standing Rules

From `AGENTS.md`:

1. **Composite-FK tenancy:** Every tenant-owned table has `UNIQUE(id, user_id)`. Cross-tenant access returns 404, never 403.
2. **Tenancy-matrix tests:** For every new route that takes an ID, a test must fail if user B can access user A's data.
3. **$0 constraint:** No app-funded AI quota. Free tiers only (Render, Neon, GitHub Actions).
4. **Human-in-the-loop:** AI generates drafts; humans copy them into LinkedIn. No auto-send.
5. **Screenshots:** 375/768/1280 px, light mode, fake data only.