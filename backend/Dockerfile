# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN useradd --create-home --uid 10001 aforo && chown -R aforo /app
USER aforo
ENV PATH="/app/.venv/bin:$PATH" PORT=8000
EXPOSE 8000
# Render's free plan has no pre-deploy step: migrate, ensure the app role, then serve.
CMD ["python", "-m", "scripts.start"]
