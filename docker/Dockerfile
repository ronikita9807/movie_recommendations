# Stages:
#   base    — runtime dependencies + code (all layers of the production image)
#   test    — base + the `test` dependency group; CI runs pytest in it, so the
#             tests exercise exactly the layers that get deployed
#   runtime — the production image: base without extra layers. Last stage, so it is
#             the default target of `docker build` and docker-compose.yml
FROM python:3.14-slim AS base

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Install dependencies first to cache this layer independently of the source code
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY . .


FROM base AS test

# Adds only the test tools on top of the runtime environment
RUN uv sync --frozen --no-dev --group test

CMD ["pytest"]


FROM base AS runtime

CMD ["uvicorn", "apps.main:app", "--host", "0.0.0.0", "--port", "8000"]
