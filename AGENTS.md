# AGENTS.md — standing rules for every agent session

These rules apply to every change in this repository. They come from the
product owner and outrank convenience. If a task seems to require breaking
one, stop and ask.

## 1. Product hard rules

1. **No scraping.** No LinkedIn HTML parsing, no headless browsers, no
   unofficial or reverse-engineered endpoints.
2. **No automated outreach.** No auto-connecting, auto-messaging, bulk
   invitations, or auto-sending of any kind.
3. **Official interfaces only.** LinkedIn OIDC for sign-in, the official Share
   API for approved posts, the member's own `Connections.csv` export.
4. **$0 running cost.** Free tiers only (Render, Neon, GitHub Actions). AI is
   **bring-your-own-key** behind a provider-agnostic interface; the app never
   funds inference.
5. **Human in the loop.** Nothing publishes without explicit confirmation, and
   every AI result is a draft the member can reject.
6. **One tenant per row.** Every query is user-scoped; cross-tenant access
   returns 404, never 403.

## 2. Backend workflow

- Every phase adds its own tests: unit + integration, plus a tenancy-matrix
  case for **every** new route that takes an ID.
- Before saying a phase is done: `pytest` green, `ruff check` + `ruff format
  --check` clean, `mypy app tests` clean, coverage at or above the CI gate.
- Migrations via Alembic only; never edit an applied migration.
- Secrets arrive from the environment only; never commit one (gitleaks runs in
  CI).

## 3. Frontend workflow (every phase)

1. **Routes come from `docs/API.md`** — the SPA may call only routes documented
   there. It never calls LinkedIn and never holds or displays a secret.
2. **E2E with Playwright, dev only.** Never in production code paths.
3. **Screenshots**: every user-facing page at **375 px, 768 px, 1280 px**, light
   mode, inspected visually and layout defects fixed before the phase ends.
   Save to `docs/screenshots/` and use **fake demo data only** — never a real
   account's content.
4. **Report the gzipped bundle size** (`npm run build` output) in the phase
   summary.

### 3a. Design and UX

- Clean, modern, calm. One accent color, system font stack, generous
  whitespace, no decorative noise.
- **Mobile-first** layouts; **≥ 44 px touch targets** for interactive elements.
- Colors, spacing and text via **CSS variables with light and dark values**
  (Tailwind `dark:` variants); no hardcoded one-off colors.
- **WCAG 2.2 AA**: contrast, focus visibility, labels, keyboard operability;
  run axe checks on new screens.
- Every list has **empty, loading, error and rate-limit states**. Network
  hiccups on cold-start hosts show a friendly **"the server is waking up"**
  state, not an error.
- **Destructive actions require typed or otherwise explicit confirmation** —
  never a bare confirm dialog on a single click.
- **Every AI result has a Copy button and never a send button.** Sending is a
  separate, human, confirmed action.
- Errors are specific and human; no stack traces, no raw codes in the UI.

## 4. End-of-phase protocol

Finish every phase with a summary that lists:

- tests added/total and coverage,
- screenshots taken (paths, widths),
- skills used,
- flags: anything unfinished, unverified (e.g. CI status), or deferred.

Then **stop and wait for the owner's approval** before starting the next
phase. Approval is per phase; it is never assumed.

## 5. Phase scope discipline

Each phase delivers one capability (Phase 2 = Network CRM only). Later-phase
quality requirements (job assistant, note variants, content studio, publishing
confirm, encrypted AI keys, cascading account deletion) are implemented in
their own phase, not ahead of it.
