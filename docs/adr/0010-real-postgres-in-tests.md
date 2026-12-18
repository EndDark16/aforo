# 0010. Real PostgreSQL in tests

**Status:** accepted

## Context

The hardest guarantees in Aforo live in PostgreSQL itself:

- row locks and the re-checked `WHERE` of a conditional update;
- `ON CONFLICT`;
- `SKIP LOCKED`;
- forced row-level security, roles and `SECURITY DEFINER` functions.

None of them exist in SQLite, and mocks would only test our assumptions about them.

## Options

1. **SQLite in memory.** Fast, but different SQL, no RLS, no row locks.
2. **Mocked repositories.** Fast, and proves nothing about concurrency or isolation.
3. **Real PostgreSQL 18**, the same major version as Neon, with the real migrations and the real
   non-owner app role.

## Decision

Option 3.

- **Local:** Docker Compose (port 5433).
- **CI:** a `postgres:18` service. (The suite started on 16; when production on Neon turned out to
  run 18.7, the whole suite, race tests included, was run on 18 before switching.)
- **Setup:** the suite migrates a fresh database with Alembic, creates `aforo_app` and connects as
  that role, exactly like production.
- **Determinism:** each test uses its own studio (no truncation needed) and a frozen clock injected
  into the app.
- **Layers:**

  | Suite | What it covers |
  |---|---|
  | Unit | Pure domain rules |
  | Integration | Through HTTP with httpx |
  | Property-based | Hypothesis sequences through the API |
  | Isolation | Every route, across studios |
  | Migrations | Upgrade and downgrade |
  | Concurrency | Real parallel connections, `-m concurrency`, repeated in CI |

## Consequences

- Races, RLS and idempotency are tested against the engine that enforces them; the bugs found
  this way are listed in `PROGRESS.md`.
- The backend suite needs Docker locally and takes about a minute; CI runs it in parallel with the
  race tests.
- Coverage thresholds (85 % total, 95 % per `domain.py`) are enforced in CI.
