# Phase 4A — AI provider, claim validation, Outreach Drafter

Phase 4A only. Content Studio and voice profiles remain Phase 4B.

## What shipped

- Provider-agnostic `LLMProvider` interface with a deterministic mock (tests and CI
  never call a real API) and an OpenAI-compatible Chat Completions adapter.
- The user's key is decrypted only at call time, sent only in the Authorization
  header, never logged and never placed in an error. Base URL and model names come
  from server config only.
- Timeouts, output-token cap, provider/quota/rate-limit error mapping, and
  `ai_usage_events` records for success and failure.
- Job drafts now come from the member's stored profile via AI, with the existing
  template path as fallback for provider failure or a missing key. A draft with an
  unsupported claim is rejected (`502 ai_output_rejected`) and never saved.
- Outreach Drafter: pasted person text + goal, exactly three notes with distinct
  labelled angles, each ≤ 300 characters enforced in code, three-step follow-up,
  near-duplicate rejection, and the same post-generation claim check.
- Outreach drafts are tenant-owned (`outreach_drafts` with composite
  `(id, user_id)` uniqueness) and exposed through documented routes.
- Frontend Outreach page and Job Detail AI states: loading, error, rate-limit,
  rejected-output, template-fallback, and “add your AI key in Settings”.

## Guarantees and the tests that prove them

| Guarantee | Test |
| --------- | ---- |
| Invented job claim is blocked and nothing is stored | `tests/integration/test_job_ai.py::test_invented_claim_is_rejected_and_nothing_is_saved` (3 parametrised cases) |
| Invented outreach claim is blocked | `tests/integration/test_outreach.py::test_invented_claim_is_rejected` |
| Injection text is data, not instructions | `tests/integration/test_job_ai.py::test_injection_text_is_data_not_instructions`, `tests/integration/test_outreach.py::test_injection_in_pasted_text_is_neutralised`, `tests/unit/test_prompts_and_claims.py::TestNeutralise` |
| Notes over 300 characters are rejected | `tests/integration/test_outreach.py::test_note_over_300_characters_is_rejected` |
| Near-duplicate notes are rejected | `tests/integration/test_outreach.py::test_near_duplicate_notes_are_rejected` |
| Key never leaks into errors and provider failures are coded | `tests/unit/test_provider.py` |
| Existing gaps-only and “skill never appears” behaviour | `tests/unit/test_job_service.py`, `tests/integration/test_job_routes.py` |
| Tenant isolation on every new ID route | `tests/security/test_tenancy_matrix.py` (outreach GET/DELETE) |
| Outreach UI has copy-only actions and all list states | `frontend/src/pages/outreach/Outreach.test.tsx` |
| Job UI explains fallback, rejection and missing key | `frontend/src/pages/jobs/JobDetail.test.tsx` |

## Verification

- Backend: **355 passed**, coverage **92%** (CI gate 85%).
- `ruff check .`, `ruff format --check .`, `mypy app tests` clean.
- Frontend: **61 tests in 12 files** passing; `npm run typecheck` and
  `npm run build` clean.
- Bundle: `index-*.js` **365.38 kB / 104.49 kB gzip**, CSS **30.20 kB / 6.25 kB
  gzip**.
- Screenshots: 13 pages × 375 / 768 / 1280 px, light mode, fake demo data in
  `docs/screenshots/` (including `outreach-*.png`).
- axe: no serious or critical violations on any page (13 checked).

## Reviews

- Independent security and code-review subagents were run against the Phase 4A
  diff; results are recorded in the phase report.

## Flags

- Phase 4B (Content Studio, voice profiles) is not started.
- Demo screenshots use seeded fake data; no real account content.
- CI status is recorded in the final phase report with the run URL and all six job
  statuses.
