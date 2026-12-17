# Contributing

## Workflow

1. Create a branch from `main`: `feat/...`, `fix/...`, `docs/...`, `ci/...`.
2. Commit with [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`,
   `test:`, `refactor:`, `ci:`, `build:`, `chore:`). The PR title must follow the same format; it becomes
   the squash commit and drives the changelog.
3. Open a pull request. `ci` and `e2e` must pass. Merge with squash.
4. release-please opens a release PR; merging it tags the version and updates `CHANGELOG.md`.

### Hotfix

Branch `fix/...` from `main`, add a regression test, open a PR titled `fix: ...`. After merge,
release-please proposes a PATCH release.

## Local setup

```powershell
docker compose up -d db mailpit
cd backend
uv sync
uv run python -m scripts.create_app_role   # needs APP_DB_PASSWORD and MIGRATIONS_DATABASE_URL
uv run alembic upgrade head
uv run python -m scripts.seed_demo
uv run uvicorn app.main:app_factory --factory --reload
```

## Checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -m "not concurrency" --cov
uv run pytest -m concurrency
```

Rules: no skipped or disabled tests, coverage never lowered (85% total, 95% per `domain.py`), and
every `noqa` / `type: ignore` carries a justification comment.
