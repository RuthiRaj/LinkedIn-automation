# LinkedIn Copilot

A human-in-the-loop copilot for your **own** LinkedIn activity. It drafts posts,
organises the connections you exported yourself, and reminds you what you meant
to follow up on. You approve every word before anything is published.

## The hard rules

These are product constraints, not preferences. Nothing in this repository may
break them:

1. **No scraping.** No LinkedIn HTML parsing, no headless browsers, no unofficial
   or reverse-engineered endpoints.
2. **No automated outreach.** No auto-connecting, no auto-messaging, no bulk
   invitations.
3. **Only official interfaces.** LinkedIn OpenID Connect for sign-in, the official
   Share API for publishing posts you approved, and the `Connections.csv` file
   LinkedIn lets you download yourself.
4. **Only your data.** Every table is scoped to one user, every query is scoped,
   and cross-tenant access returns 404.
5. **Nothing publishes without two explicit confirmations.**

If a feature cannot be built without breaking one of these, it does not get
built.

## Stack

| Layer    | Choice                                                        |
| -------- | ------------------------------------------------------------- |
| API      | Python 3.12, FastAPI, SQLAlchemy 2.0 (typed), Alembic, Pydantic v2 |
| Database | PostgreSQL in production, SQLite for dev and tests            |
| Web      | React 19, Vite, Tailwind CSS 4, React Router                  |
| Auth     | LinkedIn OIDC, server-side sessions, `HttpOnly` cookies, CSRF |
| AI       | Provider-agnostic, **bring your own key**, no app-funded quota |
| Deploy   | One Docker image on Render (SPA + API on the same origin)     |

## Runs at $0

The project is designed to run without spending money and without a credit card:

- **API + web**: Render's free web service (one Docker image, SPA and API on the same origin).
- **Database**: Neon's free Postgres. Render's free Postgres is *not* used because it expires
  after 30 days.
- **AI**: off by default. A member brings their own provider key; the deployment never pays for
  inference. See [docs/AI-PROVIDERS.md](docs/AI-PROVIDERS.md).
- **No custom domain, no email provider, no paid worker.** Reminders are in-app, and cleanup runs
  from a scheduled GitHub Actions job.

### Cold starts

Render's free service sleeps after 15 minutes idle. The first request after that takes about a
minute to wake it. The app shows a "waking the server" loading state instead of an error, so the
first visit of the day is slow but not broken. Everything after that is fast.

## Quick start

### Backend

```bash
cd backend
uv sync
cp .env.example .env          # then paste a generated ENCRYPTION_KEY
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload
```

Generate the encryption key with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Frontend

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173, proxies /api to :8000
```

LinkedIn requires an **HTTPS** redirect URI, so signing in locally needs a
tunnel. See [docs/LINKEDIN-SETUP.md](docs/LINKEDIN-SETUP.md).

### Tests and checks

```bash
cd backend
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy app tests

cd ../frontend
npm run typecheck && npm test && npm run build
```

Set `TEST_DATABASE_URL=postgresql+psycopg://…` to run the backend suite against
Postgres instead of SQLite.

## Layout

```
backend/
  app/
    api/routes/      health, public config, LinkedIn auth
    core/            crypto, sessions, CSRF, headers, logging, rate limits
    db/models/       users, sessions, oauth_credentials
    services/        LinkedIn OAuth client, accounts, tenancy
    config.py        every setting, with fail-fast validation
  alembic/           schema migrations
  tests/             unit, integration, security
frontend/
  src/lib/           API client and session context
  src/pages/         landing, login, dashboard, privacy
Dockerfile           multi-stage: build SPA, serve it from the API origin
render.yaml          one free web service; DATABASE_URL points at Neon
infra/               docker-compose (Postgres locally), Vercel split deploy
docs/                design plan, AI provider notes, LinkedIn setup notes
```

## Deployment

The default deployment is a **single origin**: the Docker image builds the SPA
and FastAPI serves it. That is what makes a `SameSite=Lax` session cookie work
without a proxy.

Steps:

1. Create a free Neon project and copy its connection string into `DATABASE_URL`.
2. Create a Render web service from `render.yaml` (free plan).
3. Set `ENCRYPTION_KEY`, `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`,
   `LINKEDIN_REDIRECT_URI`, and `APP_BASE_URL` in the Render dashboard.
4. Leave `AI_PROVIDER=none` unless you want members to bring keys; AI is never funded by the app.
5. The container runs `alembic upgrade head` on boot, so the schema is created automatically.

### Proxy and rate-limit trust boundary

Render terminates TLS and is the only ingress to the container. The image runs
uvicorn with `--proxy-headers --forwarded-allow-ips=*`, so `request.client.host`
is the member's real IP from `X-Forwarded-For` and per-IP rate limits work. This
is safe only because the container port is not publicly routable. If the image is
ever exposed directly, pin `FORWARDED_ALLOW_IPS` to the proxy CIDRs instead.

The rate limiter is process-local. The free tier runs a single uvicorn worker;
with more workers each keeps its own buckets and the effective limits multiply.
Keep one worker until the Redis-backed limiter ships.

Splitting the SPA onto Vercel is possible — `infra/vercel.json` rewrites `/api/*`
to the API so the browser still only talks to one origin. If you do that, the
LinkedIn redirect URI must point at the **web** origin, not the API origin.

See [render.yaml](render.yaml) for the full environment list.
