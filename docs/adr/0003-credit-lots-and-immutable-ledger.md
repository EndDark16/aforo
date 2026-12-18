# 0003. Credit lots and an immutable ledger

**Status:** accepted

## Context

Clients buy packages ("8 clases, 30 días"). Packages overlap and expire on different dates. A late
cancellation forfeits the credit, an on-time one refunds it, a no-show burns it and a class
cancelled by the studio refunds everyone. The balance must always be explainable, and a refund must go back to the right package.

## Options

1. **A `balance` column** on the client. Simple, but it cannot expire credits per package and
   offers no history.
2. **Ledger only**: the balance is `SUM(delta)`. Full history, but expiry per package needs
   replaying the whole history.
3. **Lots plus ledger**: each purchase creates a lot (`granted`, `remaining`, `expires_at`). Every
   change writes an immutable ledger row that points at its lot.

## Decision

Option 3. Rules:

- **Consume:** a booking takes one credit from the usable lot that expires first, locked with
  `FOR UPDATE` (`consume_one` in `credits/repository.py`).
- **Refund:** returns the credit to the lot it came from; if that lot has expired, nothing is
  refunded and the reason is shown.
- **Expiry:** a sweep writes `expire` rows for leftover credits.
- **Immutability:** ledger rows are insert-only, each with its reason (`purchase`, `booking`,
  `refund`, `refund_skipped_expired`, `no_show`, `expire`, `studio_cancel_refund`), the booking it
  explains and the actor. A correction would be a new row (`adjustment` is reserved for it), never
  an update.
- **Invariant (rule 12)**, checked by `python -m scripts.admin verify-ledger`: for every lot,
  `remaining` equals the sum of its ledger deltas; for every client, the balance equals the
  remaining credits in unexpired lots.

## Consequences

- Expiry, refunds and audits are exact, and the client sees a readable history ("Reserva Spinning
  lun 6:00 a. m. −1").
- Property tests in `backend/tests/property/test_credit_model.py` (Hypothesis): a state machine
  drives purchases, bookings, cancellations, expiry and time passing through the pure domain rules,
  and `test_random_api_sequences_keep_invariants` replays random sell/book/cancel/waitlist sequences
  through the real API, checking capacity and the ledger after every step.
- `test_one_credit_ten_sessions` shows one credit cannot pay for two classes under concurrency.
- More rows than a single balance; all reads are indexed by client.
