# Aforo — Progress

## Current phase
Phase 1–2 (backend core + test suite) complete locally; publishing the repository.

## Environment (verified 2026-12-17, Windows 11 Pro)
| Tool | Version | Status |
| --- | --- | --- |
| git | 2.56.1.windows.1 | OK — identity set per repository (noreply address) |
| gh | 2.108.0 | Logged in as `EndDark16`; scopes include `repo, workflow, project` |
| Docker | 29.9.3 / Compose v5.7.1 | Running |
| Python | 3.15.2 (py launcher) + 3.12.16 (uv-managed) | OK |
| uv | 0.13.7 | Run as `py -3.15 -m uv` |
| Node.js / npm | 26.13.1 / 11.20.0 | OK |

## Done
- Backend modular monolith: identity, studios, catalog, credits, bookings, waitlist, attendance,
  reports, notifications, audit, jobs, demo. Migrations 0001 (schema) and 0002 (RLS, roles,
  SECURITY DEFINER functions).
- Demo seed (`scripts/seed_demo.py`) and admin CLI (`scripts/admin.py`), ledger verified.
- Test suite: 165 tests (unit, integration, property/Hypothesis, isolation over every route, migrations)
  plus 5 concurrency scenarios (100/100 with `CONCURRENCY_REPEAT=20`). Coverage 86% total, 100% on
  every `domain.py`. Ruff, format and mypy strict (app, scripts, tests) clean.
- End-to-end smoke script (`scripts/smoke.py`) verified against a live local server.
- Workflows: ci, e2e, security, release-please, jobs, demo-reset.

## Bugs found and fixed (with regression tests)
- Ledger, audit and inbox order was non-deterministic for rows with the same timestamp → `seq` identity column.
- Outbox: new events were not claimable when the app clock was behind the DB clock → new events due at once.
- `idempotency_keys` had no `studio_id`/RLS (stored responses visible across tenants) → tenant table with RLS.

## Next
- Neon: authorize `neonctl auth` (browser), fetch the direct connection string into `.env`.
- Create GitHub repo, branch protection, labels, milestones, issues, Project.
- Frontend (Next.js), Playwright E2E, load test, docs and ADRs, deploy (Render + Vercel), releases.

## Decisions
- Backend targets Python 3.12 (Docker image `python:3.12-slim`).
- Local Postgres on host port 5433; owner role is not a superuser (mirrors Neon).
- Code existed before the GitHub repository, so the backend lands as the initial commit; later work goes through PRs.
- Required checks are the aggregator job `ci` and the job `e2e` (API smoke now, Playwright later).

## Blockers
- Neon authorization pending in the browser (the CLI times out after 10 minutes).
