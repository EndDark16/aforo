# Architecture

Aforo is a modular monolith ([ADR 0001](adr/0001-modular-monolith.md)): one FastAPI process, one
PostgreSQL database shared by every studio under forced row-level security, and a Next.js web app
that reaches the API through its own origin.

## Deployment view

```mermaid
flowchart LR
    browser([Browser]) -->|HTTPS, same origin| web[Next.js on Vercel<br/>pages + /api proxy]
    web -->|/api/* rewrite| api[FastAPI on Render<br/>Docker, one Uvicorn process]
    api -->|asyncpg, role aforo_app, RLS| db[(Neon PostgreSQL 18)]
    api --> outbox[[Outbox dispatcher<br/>in-process]]
    outbox -->|SKIP LOCKED| db
    outbox -->|optional| mail[Resend / SMTP]
    gha[GitHub Actions cron] -->|POST /internal/jobs/*<br/>X-Jobs-Secret| api
```

- The browser only talks to the web app's origin, so the refresh cookie is first-party
  ([ADR 0007](adr/0007-next-proxy-first-party-cookies.md)).
- The API connects as `aforo_app`, a role without `BYPASSRLS`; migrations run as the owner
  ([ADR 0006](adr/0006-forced-rls-roles-security-definer.md)).
- Emails are always stored as notifications (the demo inbox); they are also sent when a provider is
  configured.
- Sweeps are HTTP jobs fired by GitHub Actions ([ADR 0008](adr/0008-github-cron-sweeps.md)).

## Backend layout

```
backend/app/
  core/            infrastructure shared by every module
    db.py            engine, UnitOfWork (one transaction, tenant pinned with set_config)
    tenancy.py       principal (user, studio, role) from the access token
    idempotency.py   Idempotency-Key handling (ADR 0004)
    outbox.py        dispatcher (ADR 0005)
    security.py      Argon2 hashing, JWT, refresh-token rotation
    errors.py        error codes → RFC 9457 problem responses
    rate_limit.py    sliding-window limiter for auth routes
  modules/<name>/  identity, studios, catalog, credits, bookings, waitlist, attendance,
                   reports, notifications, audit, jobs, demo
    domain.py        pure rules (100 % covered)
    repository.py    SQL
    service.py       use cases, one transaction each
    schemas.py       API models
    api.py           routes
```

## Booking a class

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (web)
    participant A as API
    participant DB as PostgreSQL
    C->>A: POST /v1/bookings {session_id}<br/>Idempotency-Key: k
    A->>DB: BEGIN; set_config('app.studio_id', s, true)
    A->>DB: INSERT idempotency_keys (s, user, k, hash) ON CONFLICT DO NOTHING
    alt key already stored
        DB-->>A: stored response
        A-->>C: same status and body as the first time
    else new key
        A->>DB: UPDATE class_sessions SET booked_count = booked_count + 1<br/>WHERE id = :id AND booked_count < capacity RETURNING ...
        alt no row (class full)
            A->>DB: store 409 SESSION_FULL for k; COMMIT
            A-->>C: 409 SESSION_FULL → "¿Quieres entrar a la lista de espera?"
        else seat taken
            A->>DB: lot expiring first FOR UPDATE; remaining - 1
            A->>DB: INSERT bookings, credit_ledger (-1), audit_log, outbox_events
            A->>DB: store 201 response for k; COMMIT
            A-->>C: 201 booking + new balance
        end
    end
```

Everything from the idempotency claim to the outbox event is one transaction: a failure anywhere
rolls back the seat, the credit and the ledger together.

## Cancelling with a waitlist

```mermaid
sequenceDiagram
    autonumber
    participant A as Client A
    participant API as API
    participant DB as PostgreSQL
    participant D as Outbox dispatcher
    participant B as Client B (1st on waitlist)
    A->>API: POST /v1/bookings/{id}/cancel
    API->>DB: lock session; booking → cancelled; refund to its lot (if on time)
    API->>DB: first waiting entry → offered (expires_at); seat stays reserved
    API->>DB: outbox: booking.cancelled, waitlist.offered; COMMIT
    API-->>A: 200 {credit_refunded}
    D->>DB: app_claim_outbox() … FOR UPDATE SKIP LOCKED
    D->>DB: notifications (inbox) + email; processed_at = now
    B->>API: POST /v1/waitlist/{entry}/accept (Idempotency-Key)
    API->>DB: offer still live? consume credit, booking confirmed; COMMIT
    API-->>B: 201 booking
    Note over API,DB: If B does not answer, expire-offers (cron) or the next read<br/>treats the offer as expired and offers the seat to the next person.
```

## Data model

```mermaid
erDiagram
    studios ||--o{ studio_members : has
    users ||--o{ studio_members : "belongs as owner/coach/client"
    users ||--o{ refresh_tokens : "rotating family"
    studios ||--o{ class_types : offers
    class_types ||--o{ schedule_templates : "weekly slot"
    class_types ||--o{ class_sessions : "instance"
    schedule_templates |o--o{ class_sessions : generates
    studios ||--o{ packages : sells
    packages ||--o{ purchases : "sold as"
    purchases ||--|| credit_lots : creates
    credit_lots ||--o{ credit_ledger : "movements"
    credit_lots |o--o{ bookings : "paid with"
    class_sessions ||--o{ bookings : has
    class_sessions ||--o{ waitlist_entries : has
    bookings |o--o{ credit_ledger : "explains"
    studios ||--o{ outbox_events : emits
    outbox_events |o--o{ notifications : produces
    studios ||--o{ audit_log : records
    studios ||--o{ idempotency_keys : stores

    class_sessions {
        uuid id
        timestamptz starts_at
        int capacity
        int booked_count "CHECK booked_count <= capacity"
        text status "scheduled | cancelled | completed"
        bool attendance_taken
    }
    credit_lots {
        uuid id
        int granted
        int remaining
        timestamptz expires_at
    }
    credit_ledger {
        bigint seq "total order"
        int delta
        text reason "purchase | booking | refund | refund_skipped_expired | no_show | expire | studio_cancel_refund | adjustment"
    }
    bookings {
        uuid id
        text status "confirmed | cancelled | cancelled_late | cancelled_by_studio | attended | no_show"
        uuid lot_id
    }
    waitlist_entries {
        int position
        text status "waiting | offered | accepted | expired | left"
        timestamptz offer_expires_at
    }
```

Every table except `users` and `job_runs` carries `studio_id` and a `tenant_isolation` policy.
`users` is global: one email can belong to several studios. Each membership (`studio_members`) has
its own role.

## Invariants

| # | Invariant | Enforced by | Proven by |
|---|---|---|---|
| 1 | `booked_count` ≤ `capacity`, and it equals the confirmed bookings plus seats held by live offers | Conditional update + `CHECK` | `test_fifty_clients_race_for_three_spots`, load test |
| 2 | A lot's `remaining` = sum of its ledger deltas; balance = unexpired `remaining` | Lots + insert-only ledger | `test_random_api_sequences_keep_invariants`, `verify-ledger` |
| 3 | One request effect per idempotency key | Unique `(studio_id, user_id, key)` | `test_same_idempotency_key_twenty_times` |
| 4 | Every outbox event processed once | `SKIP LOCKED` claim | `test_two_dispatchers_process_each_event_once` |
| 5 | No studio sees or writes another's rows | Forced RLS, app role | `tests/isolation/`, E2E isolation test |
