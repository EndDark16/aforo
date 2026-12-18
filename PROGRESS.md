# Aforo — Progress

## Current phase
MVP complete: v1.0.0 published and running in production.

- Web: https://aforo-reservas-one.vercel.app (Vercel)
- API: https://aforo-api-5rzb.onrender.com (Render, free plan), docs at `/docs`
- Database: Neon PostgreSQL 18.7

## Releases
| Version | Status | Content |
| --- | --- | --- |
| v0.1.0 | Published 2026-12-18 | Backend core, test suite, CI |
| v0.2.0 | Published 2026-12-18 | Web app (#22): clients, coaches, owners |
| v0.3.0 | Published 2026-12-18 | Spec §11 gaps (#26), Compose E2E, prod smoke, npm audit |
| v1.0.0 | Published 2026-12-18 | Load test, docs, ADRs, Render Blueprint (#27); production fixes (#30, #31) |

## Done
- Backend modular monolith (12 modules), migrations 0001/0002 (forced RLS, app role, SECURITY DEFINER).
- Web app (Next.js 16): landing with the five challenges, client calendar ("3 de 12 cupos"),
  optimistic booking with rollback, waitlist offers, inbox for every role, coach day view, owner
  dashboard/schedule/packages/sales/clients/team/settings/audit, waking-server and offline states,
  silent token renewal.
- Tests:
  - Backend: 172 tests plus 5 race scenarios. Coverage 85.89 %, every `domain.py` 100 %.
  - Web: 48 Vitest tests.
  - Browser: 10 Playwright tests on the production build. These cover the waitlist offer between
    two clients, a sale raising the balance, coach attendance and cross-studio isolation.
- Load test (200 users, 2 min): 17 829 requests, 0 errors, p95 97 ms, 84/84 seats, ledger OK
  (`docs/load-test.md`).
- Workflows:
  - ci, e2e (Docker Compose stack);
  - security (gitleaks, pip-audit, npm audit; weekly as well);
  - release-please, jobs, demo-reset;
  - smoke-prod (waits for the deployed commit on `/health`).
- Docs:
  - README, with a Spanish summary;
  - `docs/architecture.md`, 10 ADRs, `docs/api.md`, `docs/STUDY_GUIDE.md` (Spanish);
  - CONTRIBUTING (release, hotfix and deployment steps);
  - `render.yaml`.
- Neon:
  - **Database:** project `calm-darkness-39993194`, PostgreSQL 18.7, us-east-1.
  - **Setup:** migrated; `aforo_app` created (no BYPASSRLS, 16 tables with FORCE RLS, nothing
    visible without a tenant).
  - **Secrets:** owner URL, app URL and production secrets are stored in the root `.env`
    (git-ignored), never printed.

- Production verification (2026-12-18):
  - `scripts.smoke` against the API: passed.
  - Playwright (client, staff and mobile specs, 7 tests) against the Vercel URL: passed.
  - `verify-ledger` on Neon: `Ledger OK`.
  - `job_runs`: the five sweeps and `reset-demo` succeeded; the demo reset takes about 3 minutes.
  - Landing page: no console errors; the session survives a reload; logout clears both cookies.
- GitHub secrets `API_BASE_URL`, `JOBS_SECRET` and `WEB_BASE_URL` set; issue #19 closed.

## Bugs found and fixed (with regression tests)
- Ledger, audit and inbox order non-deterministic for equal timestamps → `seq` identity column.
- Outbox: new events not claimable when the app clock was behind the DB clock → new events due at once.
- `idempotency_keys` had no `studio_id`/RLS → tenant table with RLS.
- Pasted email with spaces rejected (validated before trimming) → normalize, then validate.
- `slugify` could leave a trailing dash after truncation → truncate before stripping.
- Calendar offered booking after the booking window closed → API exposes the window; UI shows "Cerrada".
- Optimistic booking closed the dialog and renewed the Idempotency-Key before the request
  (API answered 400) → the key travels with the mutation.
- Tests ran on PostgreSQL 16 while Neon runs 18 → full suite verified on 18; local and CI moved to 18.
- Anonymous visitors called `/v1/auth/refresh` on every page load (401 in the console) → readable
  `aforo_session` hint cookie; the web app refreshes only when it is present.
- A rejected refresh never cleared the cookie (headers on the injected response are dropped when an
  exception handler renders the error) → the route renders the problem response itself.
- Production demo reset: curl's 90 s timeout retried the POST and the retry purged the tenant
  mid-seed → advisory lock (409 for a concurrent reset); the workflow sends one long POST.
- `jobs` failed every run before the secrets existed → workflows skip cleanly without them.

## Decisions
- Release PRs are merged with **rebase** after re-authoring their single commit, so release commits
  on `main` carry the owner as author. Squash-merging a bot PR attributes it to
  `github-actions[bot]`; that happened once, for v0.1.0 (commit 8504528, already tagged, not rewritten).
- Backend on Python 3.12; PostgreSQL 18 everywhere (same major version as Neon).
- Render region `virginia`, next to Neon's us-east-1.
- `NEXT_PUBLIC_SITE_URL` is the `metadataBase` for Open Graph previews.
- Auth rate limit stays 10/min per IP (spec); configurable via `AUTH_RATE_LIMIT_PER_MINUTE`, raised
  only in E2E and load tests where every user shares one IP.

## Notes for the owner
- The Playwright "new owner registers a studio" test created `estudio-prueba-00807904` in
  production during verification; it was deleted from Neon on 2026-12-18 (one owner, one membership,
  one refresh token, one audit entry). Run only the demo specs against production: the client
  and staff specs also register accounts, so clean up after them the same way.
- GitHub lists `github-actions[bot]` as the publisher of each release object (release-please
  creates them); the release commits on `main` from v0.2.0 on are authored by the owner.
- Free-plan limits: the API sleeps after 15 minutes idle (first request takes about a minute);
  GitHub may delay scheduled workflows and disables them after 60 days without activity.

## Blockers
None.
