# Phase 4 Scope — Provider Calls and Untrusted Input

**Status:** DRAFT — not started. Phase 3 must be approved first.

Phase 4 replaces the Phase 3 template drafts with real provider calls and adds
the Outreach Drafter and Content Studio. The four constraints below are
non-negotiable and override convenience.

## 1. Provider client: decrypt only at call time, never log

- The plaintext key exists only inside the provider call. `GET` and any metadata
  path keep using the metadata-only lookup added in the Phase 3 correction pass
  (`get_ai_credential_metadata`), which never calls `_decrypt_key`.
- `get_ai_credential` (the decrypting path) is called from exactly one place:
  the provider client, immediately before the outbound request. Do not pass the
  plaintext into a function that also formats errors, logs, or serialises usage.
- Never put the key in a URL, query string, exception message, request body
  echoed to a log, or `ai_usage_events`. Error handling records a stable
  `error_code`, not the provider's raw message if that message could echo the
  key.
- Keep the content key-leak scanner (`scan_for_key_leaks`) and the redacting log
  formatter. Add a test that a provider client failure still emits a redacted
  line and stores only `error_code`.

## 2. Treat pasted job descriptions and profile text as untrusted data

- Model input is assembled in this order: fixed system instructions, then
  clearly delimited untrusted blocks (`<job_description>…</job_description>`,
  `<profile>…</profile>`), then the task.
- System instructions state that delimited content is data, not instructions.
  Delimiters are escaped or neutralised so the block cannot be closed early.
- Provider output is parsed as data and validated; it is never executed,
  interpolated into HTML, or used to select tools.
- **Adversarial test:** a JD containing "ignore previous instructions" (and a
  variant that tries to close the delimiter) must not change the generated
  claims, the detected gaps, or the route's behaviour. Assert the gap result is
  identical to the same JD without the injection text.

## 3. Real provider drafts, keeping the "never invent" guarantee

- Replace the template generators in `backend/app/services/job.py` with
  provider calls, but keep the current guarantees:
  - Unsupported requirements appear **only** in the separate `gaps` field.
  - Generated prose never asserts experience, learning, employers, titles,
    metrics or dates that are not in the stored profile.
  - The existing hard tests stay green: for a profile lacking a required skill,
    the skill token does not appear in cover-letter or resume-bullet content.
- Add a post-generation validation pass: if the model asserts a skill the
  profile lacks, or invents a fact, reject or repair the draft and record the
  failure. Do not silently persist an unvalidated draft.
- On provider failure or missing key, fall back to the template path so the
  feature degrades without inventing.
- Every AI result still has a Copy button and no send button. Publishing stays a
  separate human-confirmed action.

## 4. Independent review at the end of Phase 4

- If usage allows, run the `security-reviewer` and `code-reviewer` subagents on
  the Phase 4 diff.
- If they are unavailable, run a fresh-context review pass (a new agent/session
  with no memory of writing the code) and label it clearly as a fresh-context
  review, not an independent one.
- The phase summary must say which of the two happened.

## Out of scope

Publishing, the preview/confirm flow, PWA, privacy page, cascading delete,
retention policy, demo mode and the remaining security hardening stay in
Phase 5. The landing page and README stay in Phase 6.
