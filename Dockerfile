# The site (ADR 22): the API and the built web app in one process, over Postgres.
# Needs XBRL_API_DATABASE_URL. Listens on PORT, which Render sets.

FROM node:22.24.0-trixie-slim@sha256:8aab0e10f343ab58893adc2250a47ec2bd1d3bf0d255e2d971a3045abbaea4e1 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json web/.npmrc ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS python
WORKDIR /app
COPY --from=uv /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-default-groups --group api --no-install-project
COPY src/ src/
RUN uv sync --locked --no-default-groups --group api --no-editable

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY --from=python /app/.venv .venv
COPY --from=web /web/dist web
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 XBRL_API_WEB_DIR=/app/web
RUN useradd --system --no-create-home site
USER site
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn xbrl_lakehouse.api.app:ApiApp.create --factory --host 0.0.0.0 --port ${PORT:-8000}"]
