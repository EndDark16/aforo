# Aforo — Progress

## Current phase
v1.1.0 (UX audit, `docs/ux/AUDIT.md`) and the v1.1.1 patch are published and running in
production: all 29 findings (C1–C5, I1–I17, P1–P7) fixed, one PR per group, quality gates in CI.
Nothing is pending.

- Web: https://aforo-reservas-one.vercel.app (Vercel)
- API: https://aforo-api-5rzb.onrender.com (Render, free plan), docs at `/docs`
- Database: Neon PostgreSQL 18.7

## v1.1.0 progress
| Group | Findings | Status | PR |
| --- | --- | --- | --- |
| 1 | C2: E2E isolated in `e2e-smoke` | Done | #34 |
| 2 | C1: calendar opens on today | Done | #36 |
| 3 | C3: realistic six-month seed | Done | #37 |
| 4 | C4, C5: StatusBadge, mobile card tables | Done | #38 |
| 5 | I1–I6: sign-in, studio pages, sign-out, coach view, phone nav, attendance | Done | #39 |
| 6 | I7–I12: front-desk sale, client file, cancellation deadlines, offers and unread inbox, packages, history | Done | #40 |
| 7 | I13–I17: dashboard, schedule, audit, settings, packages | Done | #41 |
| 8 | P1–P7: titles, free spots, dates, demo names, home, empty states, tone and focus | Done | #42 |
| 9 | Quality gates (axe, overflow, Lighthouse, console, screenshots) | Done | #43 |
| 10 | README for v1.1.0, smoke-prod waits for the deployed backend commit, release | Done | #44, #35 |
| 11 | Late-cancel button contrast and phone layout (found by the axe gate), v1.1.1 | Done | #46, #47 |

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
  both now fit. Auth, privacy and error pages gained a `<main>` landmark and an `<h1>`. Grids that
  stack to one column on phones now say `grid-cols-1` (`minmax(0, 1fr)`): an implicit column grows
  to the full width of truncated text, which pushed `/estudio` past 375 px with CI's data.
- **I1.** The sign-in page finds the studio by name (`GET /v1/public/studios?q=`, active studios
  only, never `e2e-smoke`, at most five, own rate limit of 120 per minute) and remembers the last
  studio in `localStorage` (`useSyncExternalStore`, so the server render and hydration agree). The
  page explains that clients enter through their studio's link and that a forgotten password is reset
  by the studio. The owner resets it from the client's file: `POST /v1/members/{id}/reset-password`
  gives a temporary password shown once, the old one and all sessions stop working, and the change is
  audited. It is refused for owners, demo members and accounts that also belong to another studio
  (resetting there would lock them out elsewhere); the button is hidden in the demo.
- **I2.** `/e/{slug}` and its sign-up page read the studio's public name (`GET
  /v1/public/studios/{slug}`). An unknown slug shows "No encontramos este estudio" with links home and
  to the studio search, instead of a form that can only fail.
- **I3.** Signing out of the demo lands on the home page with its demo buttons; a real account lands
  on the sign-in page with its studio already chosen. The guard of the page being left no longer
  races the sign-out to `/ingresar`, and the demo buttons reset with the navigation (Next keeps the
  home page alive in the background).
- **I4.** The coach's home has two tabs, "Hoy y mañana" and "Semana", so the week is no longer
  repeated under today's list. Classes are in time order, the coach's own carry "Tu clase" with an
  icon, finished or cancelled ones are dimmed and say so, and class and coach names wrap instead of
  being cut.
- **I5.** Every role gets a bottom bar on phones (four destinations). The menu shows who is signed
  in (name, role and studio), only the pages missing from the bar, "Cambiar contraseña", "Política de
  privacidad" and "Salir". On phones the header keeps only the menu and the logo.
- **I6.** Attendance starts with everyone present; staff tap "No asistió" only for who missed. A
  sticky "Guardar asistencia (n)" button stays above the bottom bar and sends only what changed.
  Phones read "310 000 0016" and dial through `tel:+57…`. Only waitlist seats carry a tag. Before
  attendance opens (one hour before class) nothing is marked and the controls are disabled.
- **I7.** The sale dialog searches clients by name, email or phone (`/v1/clients?q=`) and can sign
  up a new client in place (`POST /v1/clients`, staff confirm the privacy notice; an existing account
  is linked, an existing member is refused). Only active packages are offered, and a review step
  shows client, package, credits, expiry, payment method and total before "Confirmar venta".
- **I8.** The whole client row opens the file. The list shows balance, next expiry and last visit
  (computed in one query, `client_summaries`); a status badge appears only when the client is
  blocked ("Bloqueada hasta …") or inactive.
- **I9.** Each upcoming booking, the class dialog and the confirmation email say until when the class
  can be cancelled without losing the credit. Cancelling always asks first, naming class, day and
  hour and whether the credit comes back. Staff cancel from the client file with the same rules.
- **I10.** The waitlist text uses the studio's real offer window (`offer_ttl_minutes`, now in
  `/v1/me` with `cancel_cutoff_hours`). An offered seat stays pinned above the calendar with its
  countdown, "Aceptar cupo" and "Rechazar". Inbox messages have `read_at` (migration 0005): unread
  ones are bold with "Nuevo", the nav shows the count, and opening a message marks it read.
- **I11.** Each package shows its name, purchase date, expiry and "x de y disponibles"; used up or
  expired ones fold under "Paquetes anteriores". Movements are already cards on phones.
- **I12.** "Próximas" holds only confirmed seats still to come; everything else is history, newest
  first, paged with "Ver más" (`/v1/bookings/me/history`, `/v1/clients/{id}/bookings/history`), each
  with its note ("Cancelada a tiempo · crédito devuelto", "Cancelada tarde · sin devolución",
  "Cancelada por el estudio · crédito devuelto").
- **I13.** Six figures in rows of three (two on phones). Revenue and occupancy compare month to date
  with the same stretch of the previous month (`revenue_prev_month_cop`, `occupancy_month`,
  `occupancy_prev_month` in the summary). "Clases hoy" and "Clientes con créditos" link to their
  pages. The revenue axis reads "$3 M"; heat-map cells cap their tint so the dark figures stay
  readable.
- **I14.** The page lives at `/estudio/horario`; `/estudio/catalogo` redirects there (308). Times
  read "6:30 p. m.", names wrap, capacity says "12 cupos", every weekday shows and empty ones say "Sin
  clases". Switches are green when on. The button asks the API with `dry_run: true` and says
  "Generar 120 clases" (or "Todo está publicado").
- **I15.** The API writes each audit row as a sentence (`summary`), resolving the client, class and
  time in the same query. The raw data sits behind "Ver datos técnicos". Filters: `kind` (reservas,
  ventas, horario…) and `person_id`, which matches who acted or whom it concerned; the people list
  comes from `/v1/audit/people`.
- **I16.** "Bloquear automáticamente por inasistencias" heads its own card and disables its three
  fields when off. Any change shows a fixed "Tienes cambios sin guardar · Descartar · Guardar" bar;
  leaving through a link asks first and closing the tab uses the browser prompt. The cut-off input now
  stops at 72 hours, like the API.
- **I17.** Packages keep only the "A la venta" switch; an off package is shaded and says "No
  disponible a la venta".
- **P1.** `PageHeader` and `AuthCard` name the tab: "Reservar clase · Pulso Studio (demo) · Aforo",
  "Ingresar · Aforo". A `MutationObserver` keeps it over the metadata title Next streams in later.
- **P2.** Client calendar badges say "4 libres"; full classes keep "Llena · 3 en espera".
- **P3.** Every date and time goes through `lib/format.ts`: `formatAt` for sentences ("sáb 19 dic a
  las 6:00 a. m."), `formatRange`, `formatHour` (heat map) and `formatClock` (schedule).
- **P4.** Demo buttons name the person: "Entrar como Valentina · cliente", "Andrés · coach", "Laura ·
  dueña".
- **P5.** The home page shows the product first (pitch, demo buttons, real captures at 375 and 1366
  px, what each role does) and "Cómo está construido" with the five challenges below. The captures
  are taken with `FULL_PAGE=0` from the screenshot script; `devIndicators: false` hides the Next dev
  badge in them and in phone tests.
- **P6.** `EmptyState` takes an optional `action` link; every list says what to do next.
- **P7.** Toasts end with a period and use the same words for the same event. Dialogs, alert
  dialogs and sheets return focus to the element that opened them, or to the page heading when it is
  gone (`useReturnFocus`).
- **CI.** The studio purge locks the studio's outbox events first (migration 0005), so a dispatcher
  batch still writing notifications no longer makes the smoke wipe fail.

- **Gates.** `e2e/a11y.spec.ts` runs axe (WCAG 2.1 A/AA) on every route of `e2e/routes.ts` at 375
  and 1366 px and fails on any serious or critical violation; it runs in the CI e2e job next to the
  overflow test. Fixes it forced: `--muted-foreground` darkened to `oklch(0.5 0 0)` (4.5:1 on the
  tinted secondary background), dimmed rows use the muted colour instead of `opacity`, and the
  calendar day buttons name themselves with screen-reader text instead of an `aria-label` that did
  not match the visible number.
- **Lighthouse.** `scripts/lighthouse.mjs` audits inicio, reservar and panel in mobile mode on a
  production build, signing in through the demo inside the same Chrome profile; it fails below A11y
  95, BP 95, Perf 85 and when a page is audited as a redirect. Reports and `summary.json` live in
  `docs/ux/lighthouse/`. It is run by hand (locally and against production), not in CI: scores on
  shared CI machines swing too much to gate merges on.
- **Console guard.** Every spec imports `test` from `e2e/fixtures.ts`; tests that provoke an error
  on purpose declare it with `guard.expectHttpError`.
- **Audit table.** `docs/ux/AUDIT.md` lists each finding, its fix, its PR and before/after links.

- **Deploy wait.** Render builds from `rootDir: backend` and redeploys only when `backend/` changes,
  so after the frontend-only PRs #42 and #43 the API correctly kept serving `d693cbe` and smoke-prod
  waited 20 minutes for a deploy that never comes. The wait now expects the last commit that touched
  `backend/`. Vercel deploys the web app on every push.
- **Version.** All v1.1.0 commits are `fix:`/`test:`/`docs:`, so release-please proposed 1.0.1; the
  README PR carries `Release-As: 1.1.0` in its squash body, as the mission asks for v1.1.0.

- **Late-cancel button (after v1.1.0).** The axe gate only sees a late booking when the demo has
  one at the hour CI runs; PR #45's run hit it. `--destructive` moved to red-700 (5.3:1 on its 10 %
  tint) and the booking row's text column got `basis-40` so the button wraps on phones. The new
  test uses a 72-hour cutoff so the state exists whatever the hour; it failed before both fixes.

## Releases
| Version | Status | Content |
| --- | --- | --- |
| v0.1.0 | Published 2026-12-18 | Backend core, test suite, CI |
| v0.2.0 | Published 2026-12-18 | Web app (#22): clients, coaches, owners |
| v0.3.0 | Published 2026-12-18 | Spec §11 gaps (#26), Compose E2E, prod smoke, npm audit |
| v1.0.0 | Published 2026-12-18 | Load test, docs, ADRs, Render Blueprint (#27); production fixes (#30, #31) |
| v1.1.0 | Published 2026-12-19 | UX audit C1–C5, I1–I17, P1–P7 (#34–#44); axe, Lighthouse and console gates |
| v1.1.1 | Published 2026-12-19 | Late-cancel button contrast and phone layout (#46) |

Production check (2026-12-19): demo reset, then smoke-prod walks of the three roles in `e2e-smoke`
passed after v1.1.0 and v1.1.1. A read-only query on Neon found in `pulso-demo` only the 69 seeded
members (1 owner, 2 coaches, 66 clients), no test accounts, no test audit entries, no purchases
before 5 a.m., and no `e2e-smoke` studio left. Lighthouse mobile in production (Perf/A11y/BP):
inicio 95/100/96, reservar 100/100/100, panel 100/100/100.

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
