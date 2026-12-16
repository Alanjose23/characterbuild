# Archetype Forge: one container serving the API at /forge/api and the built frontend at /forge.
FROM node:24.14.0-slim AS web
WORKDIR /web
COPY forge/web/package.json forge/web/package-lock.json ./
RUN npm ci
COPY forge/web/ ./
RUN npm run build

FROM python:3.12.16-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.2 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY core core
COPY forge forge
COPY --from=web /web/dist forge/web/dist
ENV PATH="/app/.venv/bin:$PATH" FORGE_DAILY_BUDGET_USD=5
EXPOSE 8000
USER nobody
# No access log: the inspiration search puts writer-typed text in the query string (privacy rule, D-013).
CMD ["uvicorn", "forge.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
