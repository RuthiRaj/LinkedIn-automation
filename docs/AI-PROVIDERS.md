# AI providers

The app never funds inference. There is no operator API key, no shared free quota, and no
setting that would let the deployment pay for a request. A member brings their own key, and it is
stored encrypted per user.

If AI is not configured (`AI_PROVIDER=none`, the default), every non-AI feature still works:
profile, connections, jobs, outreach reminders, content drafts written by hand, and publishing.
Only the "generate" buttons are disabled, with an explanation.

## How the layer is wired

```
AI_PROVIDER  ──▶ adapter ──▶ provider HTTP API
AI_BASE_URL  ──▶ optional override (presets supply a default)
MODEL_FAST   ──▶ extraction, variants, short copy
MODEL_QUALITY──▶ long-form post drafts
```

- `AI_PROVIDER` selects an adapter: `none`, `anthropic`, `openai_compatible`, or a named preset
  (`groq`, `gemini`, `openrouter`).
- Presets only fill in a default `AI_BASE_URL`. Model IDs stay in env because providers retire
  them without notice; a retired model must be an env change, never a redeploy.
- The user's key is decrypted in memory for one request, never returned by an endpoint, never
  logged, and deleted with the account.
- Provider `429`s become a `provider_rate_limited` problem+json response with the provider name and
  the reset window when the provider sends `retry-after` / `X-RateLimit-Reset`. The UI shows it on
  the draft, not as a generic failure.

## Verified free tiers (2026-12-04)

Check the provider's own page before relying on these; free tiers change.

| Provider | `AI_PROVIDER` | Default base URL | Free tier | Notes |
|---|---|---|---|---|
| Groq | `groq` | `https://api.groq.com/openai/v1` | e.g. `openai/gpt-oss-120b`: 30 RPM / 1K RPD / 8K TPM / 200K TPD | OpenAI-compatible; returns `429` + `retry-after` |
| OpenRouter | `openrouter` | `https://openrouter.ai/api/v1` | `:free` models: 20 RPM, 50 RPD under 10 credits / 1000 RPD at ≥10 credits | Model IDs end in `:free` |
| Google Gemini | `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai` | Free tier exists; limits vary per model and are shown in AI Studio | `429 RESOURCE_EXHAUSTED` |
| Anthropic | `anthropic` | (SDK) | No free tier; member pays | BYO key |
| Any OpenAI-compatible | `openai_compatible` | set `AI_BASE_URL` | Depends on host | Must expose `/chat/completions` |

## Presets

| Preset | `MODEL_FAST` example | `MODEL_QUALITY` example |
|---|---|---|
| `groq` | `openai/gpt-oss-20b` | `openai/gpt-oss-120b` |
| `openrouter` | `meta-llama/llama-3.1-8b-instruct:free` | `meta-llama/llama-3.3-70b-instruct:free` |
| `gemini` | `gemini-2.5-flash` | `gemini-2.5-pro` |
| `anthropic` | `claude-haiku-5-5` | `claude-sonnet-5-5` |

These are examples, not hard-coded defaults. Set the real IDs in `MODEL_FAST` and `MODEL_QUALITY`
after checking the provider's current model list. An empty model ID means "not configured" and the
feature stays disabled.

## Member setup flow

1. The member opens Settings → AI.
2. They pick a provider and paste their key.
3. The server validates the pair lazily on the first request, not at boot, so an auth-only
   deployment with `AI_PROVIDER=none` always starts.
4. The key is encrypted with Fernet and stored against that member only.
5. They can replace or delete the key at any time; deleting it disables generation for them.

## What is sent to the provider

Only the text needed for the requested draft, wrapped as untrusted data:

- the member's own stored profile text and voice guide,
- the job description they pasted, or the connection details they entered,
- the instruction for the feature.

Never sent: access tokens, session cookies, email addresses, other members' data, or the raw CSV.

## Failure modes

| Situation | Response | UI |
|---|---|---|
| No provider configured | `ai_not_configured` (400) | "Connect a provider in Settings" |
| Member has no key | `ai_key_missing` (400) | "Add your key in Settings" |
| Provider 401 | `ai_key_rejected` (400) | "The provider rejected this key" |
| Provider 429 | `provider_rate_limited` (429) | Provider name + reset window |
| Provider 5xx | `provider_unavailable` (502) | "The provider is unavailable; try again" |
| Malformed model output | `ai_bad_output` (502) | "The model returned an unusable draft" |

## Cost safety invariants

- No `*_api_key` field exists on `Settings`; a test enforces this.
- Requests use the member's key, resolved per request, never a module-level client with a shared
  credential.
- Prompts and responses are not logged. Only feature, provider, model, token counts, latency and
  status are recorded.
- Per-user and per-IP rate limits still apply, so a runaway loop cannot hammer a member's key.
