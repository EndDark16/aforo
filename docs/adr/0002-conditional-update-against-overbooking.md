# 0002. Conditional update to prevent overbooking

**Status:** accepted

## Context

A class has `capacity` seats. When the last seat frees up, dozens of clients may press "Reservar" in
the same second. Read-then-write (`SELECT booked_count` → check → `UPDATE`) lets two transactions both
read 11 of 12 and both book: the class ends with 13.

## Options

1. **Application lock** (mutex or Redis lock). Only works within one process or adds infrastructure.
2. **`SELECT … FOR UPDATE`** on the session row, then check and update. Correct, but two round trips
   and the lock is held across the application's logic.
3. **`SERIALIZABLE` isolation** with retries. Correct, but every conflict becomes an error to retry.
4. **One conditional `UPDATE`** that increments only while there is room, and reports whether it
   did.
5. **A `CHECK (booked_count <= capacity)` constraint** alone. Correct as a last line of defence, but
   failures surface as constraint errors.

## Decision

Option 4, backed by option 5:

```sql
UPDATE class_sessions SET booked_count = booked_count + 1
WHERE id = :id AND status = 'scheduled' AND booked_count < capacity
RETURNING booked_count
```

(`backend/app/modules/catalog/repository.py`). PostgreSQL takes the row lock and re-checks the
`WHERE` clause after any concurrent writer commits, so exactly `capacity` increments succeed. No row
returned means the class is full: the API answers `409 SESSION_FULL` and offers the waitlist. The
seat, the credit and the ledger row are written in the same transaction, so a later failure rolls
the seat back too. `capacity` can be lowered only to `booked_count` or above.

## Consequences

- Proven by `test_fifty_clients_race_for_three_spots` (50 concurrent clients, 3 seats, exactly 3
  bookings, repeated in CI) and by the load test: 6 000 booking attempts for 84 seats ended with 84
  confirmed and none oversold ([load-test.md](../load-test.md)).
- Hot classes serialize on one row; at boutique-studio scale (tens of seats) that is negligible.
