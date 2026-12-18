# Architecture decision records

Each record states the context, the options considered, the decision and its consequences.

| # | Decision |
|---|---|
| [0001](0001-modular-monolith.md) | One deployable FastAPI app split into modules with enforced boundaries |
| [0002](0002-conditional-update-against-overbooking.md) | A single conditional `UPDATE` claims a seat |
| [0003](0003-credit-lots-and-immutable-ledger.md) | Credits live in expiring lots; every movement is an immutable ledger row |
| [0004](0004-idempotency-table-on-conflict.md) | Idempotency keys stored in a table, claimed with `INSERT … ON CONFLICT` |
| [0005](0005-postgres-outbox-skip-locked.md) | Transactional outbox claimed with `SKIP LOCKED` by an in-process dispatcher |
| [0006](0006-forced-rls-roles-security-definer.md) | Forced row-level security, a non-owner app role and `SECURITY DEFINER` helpers |
| [0007](0007-next-proxy-first-party-cookies.md) | The web app proxies the API so the refresh cookie is first-party |
| [0008](0008-github-cron-sweeps.md) | Time-based sweeps are HTTP jobs triggered by GitHub Actions cron |
| [0009](0009-closing-classes-by-attendance.md) | Unmarked bookings become no-shows only if attendance was taken |
| [0010](0010-real-postgres-in-tests.md) | Tests run against real PostgreSQL, never SQLite or mocks |
