**[Live demo](https://aforo-reservas-one.vercel.app)** · **[API docs](https://aforo-api-5rzb.onrender.com/docs)** · **[Latest release](https://github.com/EndDark16/aforo/releases/latest)**

# Aforo

[![ci](https://github.com/EndDark16/aforo/actions/workflows/ci.yml/badge.svg)](https://github.com/EndDark16/aforo/actions/workflows/ci.yml)
[![e2e](https://github.com/EndDark16/aforo/actions/workflows/e2e.yml/badge.svg)](https://github.com/EndDark16/aforo/actions/workflows/e2e.yml)
[![security](https://github.com/EndDark16/aforo/actions/workflows/security.yml/badge.svg)](https://github.com/EndDark16/aforo/actions/workflows/security.yml)
[![release](https://img.shields.io/github/v/release/EndDark16/aforo?include_prereleases)](https://github.com/EndDark16/aforo/releases)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Booking SaaS for boutique fitness studios: class packages, limited spots, a waitlist and a credit
ledger that always adds up. Multi-tenant on PostgreSQL row-level security, built with FastAPI and
Next.js.

<p>
  <img src="docs/images/client-calendar-375.jpg" alt="Client calendar on a phone: today's classes with free spots" width="260">
  <img src="docs/images/owner-dashboard-1366.jpg" alt="Owner dashboard: revenue, occupancy and a heat map by day and hour" width="560">
</p>

## The problem

Small studios (spinning, yoga, functional) sell packs of classes and fill rooms of 8–14 people.
WhatsApp groups and spreadsheets break when the last seat of the 6 p.m. class is fought over,
credits expire unnoticed, and nobody can explain a client's balance.

Aforo gives each studio a booking calendar, a waitlist that offers freed seats automatically, and an
auditable credit history, while keeping every studio's data invisible to every other.

## Try the demo

Open the [live demo](https://aforo-reservas-one.vercel.app) and choose **Entrar como Valentina ·
cliente**, **Andrés · coach** or **Laura · dueña**: one click, no sign-up. The demo studio *Pulso
Studio* holds six months of believable activity and is reset every night.

- **Client:** book and cancel classes, join a waitlist, see credits and the inbox.
- **Coach:** today's and tomorrow's classes, rosters, attendance.
- **Owner:** dashboard, schedule, packages, sales, clients, team, policies, audit log.

The free API instance sleeps when idle; the first request can take up to a minute, and the web app
says so while it waits.

## Five technical challenges

### 1. No overbooking under concurrency

**Problem:** 50 people press "Reservar" for the last 3 seats in the same second.

**Solution:** a seat is claimed by one conditional statement, so PostgreSQL's row lock decides,
not application code:

```sql
UPDATE class_sessions SET booked_count = booked_count + 1
WHERE id = :id AND status = 'scheduled' AND booked_count < capacity
RETURNING booked_count
```

No row back means the class is full: the API answers `409 SESSION_FULL` and the UI offers the
waitlist. A `CHECK (booked_count <= capacity)` constraint is the last line of defence.

- **Test:** [`test_fifty_clients_race_for_three_spots`](backend/tests/concurrency/test_races.py)
  (repeated in CI). Under load, 6 000 attempts for 84 seats ended with 84 bookings
  ([load test](docs/load-test.md)).
- **ADR:** [0002](docs/adr/0002-conditional-update-against-overbooking.md).

### 2. Credits that always add up

**Problem:** packages overlap and expire; late cancellations, no-shows and studio cancellations
treat credits differently; balances must be explainable.

**Solution:**

- Each purchase creates a **lot** with an expiry date.
- Bookings consume from the lot that **expires first** (locked with `FOR UPDATE`), and refunds go
  back to **the same lot**.
- Every movement is an **insert-only ledger row** with a reason.
- **Invariant:** each lot's `remaining` equals the sum of its ledger deltas, checked by
  `python -m scripts.admin verify-ledger`.

**Test:** [property tests](backend/tests/property/test_credit_model.py) (Hypothesis state machine
and random sequences through the real API) and
[`test_one_credit_ten_sessions`](backend/tests/concurrency/test_races.py).

**ADR:** [0003](docs/adr/0003-credit-lots-and-immutable-ledger.md).

### 3. Safe retries: idempotency

**Problem:** gym Wi-Fi drops; the phone retries "Reservar" or "Registrar venta".

**Solution:**

- Booking, sale and offer acceptance require an `Idempotency-Key`.
- The key is claimed with `INSERT … ON CONFLICT DO NOTHING` in the **same transaction** as the
  business write, and the response is stored with it.
- Same key and same body replays the original answer, even an error. A different body gets
  `IDEMPOTENCY_KEY_REUSED`.

**Test:** [`test_same_idempotency_key_twenty_times`](backend/tests/concurrency/test_races.py)
(20 concurrent copies → one booking) and the replay tests in
[`test_bookings.py`](backend/tests/integration/test_bookings.py).

**ADR:** [0004](docs/adr/0004-idempotency-table-on-conflict.md).

### 4. Reliable waitlist with a PostgreSQL outbox

**Problem:** when a seat frees up, the next person must get an offer and an email exactly once,
and never for a change that rolled back.

**Solution:**

- The cancellation, the offer (the seat stays reserved for it) and an `outbox_events` row commit
  together.
- An in-process dispatcher claims events with `FOR UPDATE SKIP LOCKED`, writes the inbox
  notification and email, and retries with backoff.
- Expired offers move to the next person: a GitHub Actions cron sweep does it, and reads apply the
  deadline themselves anyway.

**Test:**
[`test_two_dispatchers_process_each_event_once`](backend/tests/concurrency/test_races.py),
[`test_cancel_and_book_race_with_waitlist`](backend/tests/concurrency/test_races.py), and the
browser test [A cancels → B accepts the offer](frontend/e2e/flows.spec.ts).

**ADRs:** [0005](docs/adr/0005-postgres-outbox-skip-locked.md),
[0008](docs/adr/0008-github-cron-sweeps.md).

### 5. Tenant isolation with Row-Level Security

**Problem:** many studios share one database; one forgotten `WHERE studio_id` would leak clients.

**Solution:**

- Every tenant table has `FORCE ROW LEVEL SECURITY` with the policy
  `studio_id = current_setting('app.studio_id')`. The tenant is pinned per transaction with
  `set_config(…, true)`.
- The API connects as `aforo_app`, which owns nothing and cannot bypass RLS.
- The few legitimate cross-tenant lookups (login by studio slug, refresh tokens, outbox claim,
  sweeps) are narrow `SECURITY DEFINER` functions.

**Test:** [`tests/isolation/`](backend/tests/isolation/test_tenant_isolation.py) calls **every
route** with another studio's ids and checks every table without a tenant. The browser test
checks a client of another studio never sees Pulso's schedule.

**ADR:** [0006](docs/adr/0006-forced-rls-roles-security-definer.md).

## Architecture

```mermaid
flowchart LR
    browser([Browser]) -->|same origin| web[Next.js on Vercel<br/>pages + /api proxy]
    web -->|/api/* rewrite| api[FastAPI on Render<br/>modular monolith]
    api -->|role aforo_app · forced RLS| db[(Neon PostgreSQL 18)]
    api --- outbox[[outbox dispatcher<br/>SKIP LOCKED]]
    outbox --> db
    gha[GitHub Actions cron] -->|/internal/jobs/*| api
```

- The web app proxies the API, so the refresh token is a **first-party `HttpOnly` cookie** and the
  access token lives only in memory ([ADR 0007](docs/adr/0007-next-proxy-first-party-cookies.md)).
- The backend is a modular monolith ([ADR 0001](docs/adr/0001-modular-monolith.md)): twelve
  business modules, each with `domain` (pure rules), `repository`, `service`, `schemas` and `api`.

Sequence diagrams and the data model are in [docs/architecture.md](docs/architecture.md); every
decision is in [docs/adr](docs/adr/README.md).

| Coach, phone | Home page | Audit log |
|---|---|---|
| <img src="docs/images/coach-today-375.jpg" alt="Coach view: today's and tomorrow's classes in time order" width="200"> | <img src="docs/images/landing-1366.jpg" alt="Home page with the demo buttons" width="340"> | <img src="docs/images/audit-log-1366.jpg" alt="Audit log written as sentences" width="340"> |

## Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy Core + asyncpg (raw SQL), Pydantic v2, Alembic, Argon2, PyJWT, structlog |
| Database | PostgreSQL 18 (Neon in production): RLS, `SECURITY DEFINER`, `SKIP LOCKED` |
| Web | Next.js 16 (App Router), React 19, TypeScript, TanStack Query, React Hook Form + Zod, Tailwind CSS, shadcn/ui, Recharts |
| Tests | pytest, Hypothesis, httpx, Vitest + Testing Library, Playwright, Locust |
| Tooling | uv, Ruff, mypy (strict), ESLint, Prettier, openapi-typescript |
| Delivery | GitHub Actions, release-please, Docker, Render (API), Vercel (web), Neon (database) |

## Run it locally

Requirements: Docker, Node 22+, and [uv](https://docs.astral.sh/uv/).

```powershell
docker compose up -d --build --wait     # PostgreSQL 18, Mailpit and the API (migrates on start)
docker compose exec api python -m scripts.seed_demo
cd frontend; npm ci; npm run dev        # http://localhost:3000
```

- API: <http://localhost:8000/docs>.
- Emails sent locally: Mailpit at <http://localhost:8025>.
- Developing the API outside Docker: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Tests

| Suite | Command | Result |
|---|---|---|
| Backend: unit, integration, property, isolation, migrations | `uv run pytest -m "not concurrency" --cov` | 213 tests, 86 % coverage, 100 % on every `domain.py` |
| Backend: races | `uv run pytest -m concurrency` | 5 scenarios, repeated in CI |
| Web: components and libraries | `npm run test:coverage` | 71 tests |
| Browser end-to-end (production build, Docker Compose stack) | `npm run e2e` | 47 tests (desktop + mobile), including axe and no-sideways-scroll on every screen at 375 and 1366 px |
| Production walk (throwaway `e2e-smoke` studio, after each deploy) | `E2E_SMOKE=1 npx playwright test` | 3 roles on desktop and phone; proves the public demo got no new data |
| Lighthouse, mobile (home, booking, dashboard) | `node scripts/lighthouse.mjs <url>` | Performance ≥ 99, Accessibility 100, Best practices ≥ 96 ([reports](docs/ux/lighthouse/)) |
| Load | `uv run locust -f load/locustfile.py …` | see below |

Every pull request runs lint, format, strict typing, the suites above, a check that the committed
OpenAPI contract matches the code, gitleaks, pip-audit and npm audit. Every browser test fails on a
`console.error` or an unexpected 4xx/5xx answer.

v1.1.0 came from a UX audit of the three roles: every finding, its fix, its pull request and
before/after captures at 375 and 1366 px are in [docs/ux/AUDIT.md](docs/ux/AUDIT.md).

## Concurrency and load

200 simulated clients fought over 7 classes of 12 seats for two minutes, on one desktop machine
against the production Docker image ([full report](docs/load-test.md)):

| Requests | Errors | p50 | p95 | p99 | Throughput |
|---:|---:|---:|---:|---:|---:|
| 17 829 | 0 (0 %) | 16 ms | 97 ms | 1.5 s | 150 req/s |

- **Booking:** p50 57 ms, p95 79 ms. The p99 comes from the sign-up burst during ramp-up.
- **Correctness:** all 7 classes ended exactly full: 84 of 84 seats, none oversold. `verify-ledger`
  reported `Ledger OK`.

## Repository structure

```
backend/          FastAPI app (app/core, app/modules/*), migrations, scripts, tests, load test
frontend/         Next.js app (src/app routes, components, lib), Vitest and Playwright suites
docs/             architecture, ADRs, API reference, load test, study guide (Spanish)
infra/postgres/   local bootstrap that mirrors Neon's non-superuser owner
.github/          CI, E2E, security, release-please, cron jobs, demo reset, production smoke
render.yaml       Render Blueprint for the API
```

## Deployment

- **Database:** Neon (PostgreSQL 18, us-east-1). Migrations run as the owner; the API uses
  `aforo_app`.
- **API:** Render free web service from [`render.yaml`](render.yaml). The Docker image migrates on
  start, the health check is `/ready`, and it redeploys on every push to `main`.
- **Web:** Vercel, root `frontend/`, with `API_URL` pointing at the API.
- **Jobs:** sweeps, the nightly demo reset and a post-deploy smoke test are GitHub Actions workflows
  using the `API_BASE_URL` and `JOBS_SECRET` repository secrets.

Step-by-step instructions are in [CONTRIBUTING.md](CONTRIBUTING.md#deployment).

## Limitations

- **Free-tier cold starts:** the API sleeps after 15 idle minutes; the first request takes up to a
  minute.
- **In-memory protections:** rate limits and login lockout live in the process (one instance by
  design). Several instances would need a shared store. The client IP is read from the first
  `X-Forwarded-For` hop.
- **Cron timing:** GitHub may delay scheduled sweeps by minutes and disables schedules after 60 days
  without repository activity. Deadlines are still enforced at read time.
- **No online payments:** sales are recorded by the studio (cash, transfer, Nequi).
- **CSP:** `script-src` allows `'unsafe-inline'` because Next.js inlines its bootstrap scripts
  ([ADR 0007](docs/adr/0007-next-proxy-first-party-cookies.md)).
- **Email:** sent only when a provider is configured; otherwise it stays in the in-app inbox (the
  public demo works this way).

## Roadmap

- Online payments (Wompi / Mercado Pago) with webhooks through the outbox.
- WhatsApp reminders and offers.
- Recurring bookings ("every Monday 6 a.m.") and memberships with unlimited classes.
- Rate limiting in PostgreSQL to scale beyond one instance.

## Resumen en español

Aforo es un SaaS de reservas para estudios boutique de fitness (spinning, yoga, funcional):
paquetes de clases, cupos limitados, lista de espera automática y un libro de créditos que siempre
cuadra. Cada estudio está aislado con seguridad a nivel de fila (RLS forzado) en PostgreSQL.

Resuelve cinco retos:

1. **Sin sobrecupo bajo concurrencia:** un `UPDATE` condicional.
2. **Créditos por lotes con libro inmutable:** cada movimiento queda registrado y el saldo se puede
   explicar.
3. **Reintentos seguros:** `Idempotency-Key` guardada en la misma transacción.
4. **Lista de espera confiable:** outbox en PostgreSQL con `SKIP LOCKED`.
5. **Aislamiento entre estudios:** RLS forzado y un rol sin privilegios.

Cada reto tiene su prueba y su ADR. La versión 1.1.0 corrige los hallazgos de una auditoría de
experiencia de usuario ([docs/ux/AUDIT.md](docs/ux/AUDIT.md)): calendario que abre en hoy, tablas
legibles en el celular, colores con significado, venta en recepción, auditoría en frases y pruebas
de accesibilidad (axe y Lighthouse) en cada pantalla. La [demo](https://aforo-reservas-one.vercel.app) entra con un clic
como cliente, coach o dueña. La guía de estudio en español está en
[docs/STUDY_GUIDE.md](docs/STUDY_GUIDE.md).

## License

[MIT](LICENSE) © Andrés Felipe Melo Chaguala
