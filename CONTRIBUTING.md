# Contributing

## Workflow

1. Open (or pick) an issue. Create a branch from `main`: `feat/...`, `fix/...`, `docs/...`,
   `ci/...`, `test/...`.
2. Commit with [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`,
   `docs:`, `test:`, `refactor:`, `perf:`, `ci:`, `build:`, `chore:`).
3. Open a pull request whose title follows the same format (the `pr-title` check enforces it) and
   whose body says `Closes #<issue>`.
4. The required checks `ci` and `e2e` must pass; `security` runs too. Merge with
   `gh pr merge --squash --auto --delete-branch`: the PR title becomes the commit on `main`.

## Releases

[release-please](https://github.com/googleapis/release-please) reads the Conventional Commits on
`main` and keeps a release PR (`chore(main): release x.y.z`) open with the next version and the
`CHANGELOG.md` entry.

- **Version bumps:** `fix:` → patch, `feat:` → minor. Before 1.0.0, breaking changes bump the minor
  (`bump-minor-pre-major`).
- **When to merge:** the release PR is merged when a phase is complete. Merging tags `vX.Y.Z` and
  publishes the GitHub release.
- **Merging the release PR:** it is opened by `github-actions[bot]`, and a squash merge would
  credit the bot. Re-author its single commit and push it to the release branch; that push also
  runs the required checks, which `GITHUB_TOKEN` pushes do not. Then merge with rebase so the commit
  keeps the maintainer as author:

  ```powershell
  git fetch origin release-please--branches--main--components--aforo
  git switch -c release FETCH_HEAD
  git commit --amend --no-edit --reset-author
  git push --force origin HEAD:release-please--branches--main--components--aforo
  gh pr merge <number> --rebase --delete-branch
  ```
- **Forcing a version:** add a commit with the footer `Release-As: 1.0.0`.

| Version | Content |
|---|---|
| v0.1.0 | Backend core: modules, RLS, ledger, idempotency, tests and CI |
| v0.2.0 | Web app for clients, coaches and owners, with cancellation, waitlist, outbox, sweeps and attendance |
| v0.3.0 | Landing, optimistic booking, coach day view, inbox for every role, server-status states, Compose E2E, production smoke |
| v1.0.0 | Load test, documentation, deployment |

### Hotfix

1. Branch `fix/<what>` from `main`.
2. Write a test that reproduces the bug **first** and watch it fail; then fix the cause and make it
   pass. No skipped tests, no lowered thresholds.
3. Open a PR titled `fix: <what>` with `Closes #<issue>`; merge once `ci` and `e2e` pass.
4. release-please updates its PR to the next **patch** version. Merge that release PR right away
   instead of waiting for the end of a phase.
5. Render redeploys `main` automatically. The `smoke-prod` workflow waits until `/health` reports
   the new commit and then checks the live API and web app.

## Local setup

Everything in Docker:

```powershell
docker compose up -d --build --wait
docker compose exec api python -m scripts.seed_demo
cd frontend; npm ci; npm run dev
```

API on the host, with reload (database and Mailpit in Docker). Copy `.env.example` to
`backend/.env` and fill it in:

```powershell
docker compose up -d --wait db mailpit
cd backend
uv sync
uv run python -m scripts.create_app_role   # needs MIGRATIONS_DATABASE_URL; APP_DB_PASSWORD optional
uv run alembic upgrade head
uv run python -m scripts.seed_demo
uv run uvicorn app.main:app_factory --factory --reload
```

## Checks

Backend (`backend/`):

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -m "not concurrency" --cov
uv run pytest -m concurrency
uv run python -m scripts.export_openapi ../frontend/openapi.json   # commit if it changed
```

Web (`frontend/`):

```powershell
npm run lint
npm run format:check
npm run typecheck
npm run test:coverage
npm run build
npm run e2e        # needs the API on :8000 with the demo seeded
```

Rules:

- No skipped, `xfail` or disabled tests.
- Coverage never lowered: 85 % total and 95 % per `domain.py`.
- Every `noqa` / `type: ignore` carries a justification comment.
- Zero ESLint warnings.

## Deployment

The production setup is Neon (database), Render (API) and Vercel (web). Secrets live only in each
platform's settings, in GitHub Secrets, and in a local `.env` that git ignores. Never in the
repository, never printed.

### 1. Database (Neon)

1. Create a project (PostgreSQL 18) and a database `aforo` owned by the default owner role. Take
   the **direct** connection string (host without `-pooler`) with `sslmode=require`.
2. With that owner URL as `MIGRATIONS_DATABASE_URL` and a strong `APP_DB_PASSWORD`, run in
   `backend/`:

   ```powershell
   uv run alembic upgrade head
   uv run python -m scripts.create_app_role --quiet
   ```

3. Build `DATABASE_URL` for the API from the same host:
   `postgresql://aforo_app:<APP_DB_PASSWORD>@<direct host>/aforo?sslmode=require`.

### 2. API (Render Blueprint)

1. In Render: **New → Blueprint**, connect the GitHub repository, and select `render.yaml`.
2. Render shows the variables marked `sync: false`. Fill in:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | The `aforo_app` URL from step 1 |
   | `MIGRATIONS_DATABASE_URL` | The owner URL, used for migrations on start |
   | `JWT_SECRET` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `JOBS_SECRET` | Another random value, at least 32 characters |
   | `FRONTEND_ORIGIN` | The Vercel URL (step 3); it can be added after the first deploy |
   | `SENTRY_DSN`, `RESEND_API_KEY`, `EMAIL_FROM` | Optional; leave empty |

3. Apply. The first deploy builds the image, runs migrations and starts the API. Check
   `https://<service>.onrender.com/ready`.

The live deployment uses `https://aforo-api-5rzb.onrender.com` (API) and
`https://aforo-reservas-one.vercel.app` (web); substitute your own service and project names.

### 3. Web (Vercel)

1. **Add New → Project**, import the repository, and set **Root Directory** to `frontend`. Next.js
   is detected.
2. Environment variables (Production):
   - `API_URL=https://<service>.onrender.com`
   - `NEXT_PUBLIC_SITE_URL=https://<project>.vercel.app` (Production only; it is used for Open
     Graph URLs)
3. Deploy, then copy the URL into Render's `FRONTEND_ORIGIN` (this restarts the API).

### 4. GitHub

```powershell
gh secret set API_BASE_URL     # https://<service>.onrender.com
gh secret set JOBS_SECRET      # same value as on Render
gh secret set WEB_BASE_URL     # https://<project>.vercel.app
gh workflow run demo-reset.yml # seed the public demo studio now
```

These secrets enable:

- `jobs` (sweeps every 10 minutes during studio hours, plus daily jobs);
- `demo-reset` (nightly);
- `smoke-prod` (after every push to `main`, and daily).

### 5. Verify production

`smoke-prod` does this after every deploy. By hand, with `JOBS_SECRET` in the environment:

```powershell
cd backend; uv run python -m scripts.smoke https://<service>.onrender.com
cd frontend; $env:E2E_BASE_URL="https://<project>.vercel.app"; $env:E2E_API_URL="https://<service>.onrender.com"; npx playwright test
```

Both work only in the throwaway studio `e2e-smoke`: they create it, walk the three roles through
it and wipe it (`POST /internal/jobs/purge-e2e-smoke`). Against a deployed URL Playwright runs only
that suite; the demo-based specs run against the local Compose stack. Each run ends by asking
`GET /internal/demo-activity` whether anyone created data in `pulso-demo` meanwhile, and fails if so.

With `MIGRATIONS_DATABASE_URL` pointing at Neon, `uv run python -m scripts.admin verify-ledger`
must print `Ledger OK`. The `job_runs` table should show `succeeded` runs.
