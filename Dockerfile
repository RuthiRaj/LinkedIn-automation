# syntax=docker/dockerfile:1

# ---- Frontend build -------------------------------------------------------
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- API runtime ----------------------------------------------------------
FROM python:3.12-slim AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv==0.10.9

WORKDIR /app

# Dependencies first: this layer only rebuilds when the lockfile changes.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ ./
COPY --from=web /web/dist ./frontend_dist

# Render terminates TLS and forwards the client IP. Without proxy headers every
# session stores the proxy address and per-IP limits collapse to one bucket.
#
# `FORWARDED_ALLOW_IPS=*` is safe only because Render is the sole ingress: the
# container port is not publicly routable, so the peer is always Render's edge
# proxy. If this image is ever exposed directly (docker run -p, another host,
# a second ingress), pin this to the proxy CIDRs instead. Otherwise a direct
# client can spoof X-Forwarded-For and evade per-IP limits.
ENV PATH="/app/.venv/bin:$PATH" \
    SERVE_SPA=true \
    FRONTEND_DIST=/app/frontend_dist \
    FORWARDED_ALLOW_IPS="*"

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Migrations run on boot: a fresh database must become usable without a shell.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1}"]
