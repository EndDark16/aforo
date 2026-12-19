# Aforo — Progress

## Current phase
v1.1.0 (UX audit, `docs/ux/AUDIT.md`): fixing the audit findings in document order, one PR per
group: C2 → C1 → C3 → C4/C5 → I1–I6 → I7–I12 → I13–I17 → P1–P7 → quality gates → release.
v1.0.0 is published and running in production.

- Web: https://aforo-reservas-one.vercel.app (Vercel)
- API: https://aforo-api-5rzb.onrender.com (Render, free plan), docs at `/docs`
- Database: Neon PostgreSQL 18.7

## v1.1.0 progress
| Group | Findings | Status | PR |
| --- | --- | --- | --- |
| 1 | C2: E2E isolated in `e2e-smoke` | Done | #34 |
| 2 | C1: calendar opens on today | Done | #36 |
| 3 | C3: realistic six-month seed | Done | #37 |
| 4 | C4, C5: StatusBadge, mobile card tables | In review | — |
| 5 | I1–I6 | Pending | — |
| 6 | I7–I12 | Pending | — |
| 7 | I13–I17 | Pending | — |
| 8 | P1–P7 | Pending | — |
| 9 | Quality gates (axe, overflow, Lighthouse, console, screenshots) | Pending | — |

Before screenshots (v1.0.0 in production, 2026-12-18): `docs/ux/screenshots/before/`, captured with
`frontend/scripts/ux-screenshots.mjs` (demo logins only read data).

### v1.1.0 decisions
- **C2.** Production checks (`scripts.smoke` and the Playwright `smoke-*` projects) work only in the
  studio `e2e-smoke`, which they create and wipe each run. The wipe is a SECURITY DEFINER function
  that refuses any slug but `pulso-demo` and `e2e-smoke`. `GET /internal/demo-activity` (jobs secret)
  counts the rows people created in `pulso-demo` since a moment; both checks fail if it is not zero.
  Against a deployed URL Playwright only runs the smoke projects; the demo-based specs stay on the
  local Compose stack. To respect the production limit of 10 sign-ins per minute, the desktop walk
  signs in through the form and the mobile walk resumes those sessions.
- **C1.** On phones (< 640 px) the client calendar shows one day at a time with a strip of the seven
  days, opening on today. On a computer the client's current week starts today. Today's classes the
  client can no longer book (ended, started or closed) are collapsed under "Ver clases anteriores";
  their own bookings and waitlist places stay visible until the class ends. Staff calendars are
  unchanged.
- **C3.** The demo covers six months and 66 clients with their own habits: usual hours, classes per
  week, preferred package, join date, and for a few the date they stopped coming. The first five
  months are simulated in memory and written in bulk (purchases, credit lots, bookings, ledger and
  closed classes, mirroring exactly what the services write). The last month, today and the open
  booking window are replayed as a timeline through the real use cases, so a reset costs about the
  same as before. Sales happen at the front desk (6:00 a. m. to 9:00 p. m.), only when a client runs
  out of credits. Bookings are made 1 hour to 7 days ahead, between 6:00 a. m. and 10:00 p. m.
  Members, users and audit rows carry the simulated dates, through a clock-aware database view the
  seed uses. Three new clients bought a package and barely came, so their credits expire this week.
  One regular keeps missing evening classes and ends up blocked.
- **C4.** One `StatusBadge` (`src/components/status-badge.tsx`) holds every state with its label
  and tone: green for what went well or is in force, amber for what needs attention soon, gray for
  what is over, red for problems, plus a blue `info` for neutral facts such as "Programada" or "Tu
  clase". All pairs meet AA contrast. The brand red is now used only for primary actions and links:
  offers and "few spots left" turned amber.
- **C5.** `ResponsiveTable` renders a table from 640 px up and a list of cards below. It renders one
  of the two (a media-query hook), never both hidden by CSS, so text appears once for screen readers
  and tests. The overflow test walks every route of the three roles at 375 and 1366 px. It fails if
  the page or any inner area scrolls sideways, because a table inside an `overflow-x-auto` box is cut
  just the same. That check found the heat map and the expiring-credits table on the owner panel;
  both now fit. Auth, privacy and error pages gained a `<main>` landmark and an `<h1>`.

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
