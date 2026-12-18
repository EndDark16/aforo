# 0004. Idempotency with a table and ON CONFLICT

**Status:** accepted

## Context

Phones on gym Wi-Fi time out and retry. A retried "Reservar" or "Registrar venta" must not book
twice or charge twice, and the client must still get the original answer.

## Options

1. **Natural uniqueness only** (one booking per client and session). Covers bookings but not
   purchases, which can legitimately repeat.
2. **A cache (Redis) of responses.** Extra infrastructure, and it is not atomic with the business
   write.
3. **An `idempotency_keys` table in the same database and transaction**: claim the key with
   `INSERT … ON CONFLICT DO NOTHING`, run the use case, store the response.

## Decision

Option 3 (`backend/app/core/idempotency.py`):

- Every money- or seat-changing `POST` requires an `Idempotency-Key` UUID header.
- The key is scoped to studio and user, and the table has RLS like every tenant table.
- A request hash (method, path and canonical JSON body) detects reuse of a key with a different
  body: `422 IDEMPOTENCY_KEY_REUSED`.
- The claim, the business write and the stored response commit together. A concurrent duplicate
  waits on the unique index, then replays the stored response, including business errors such as
  `SESSION_FULL`.
- The web client creates one key per intent and keeps it across retries of that intent.

## Consequences

- Covered by `test_same_idempotency_key_twenty_times` (20 concurrent identical requests → one
  booking, 20 identical answers) and the replay tests in `test_bookings.py`.
- A regression in the web app (the dialog renewed its key before the request was sent) was caught
  by the E2E suite and is pinned by a component test.
- Keys are kept for 24 h and purged by a sweep.
