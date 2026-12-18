# 0005. PostgreSQL outbox with SKIP LOCKED and an in-process dispatcher

**Status:** accepted

## Context

When a booking is cancelled, the first person on the waitlist must get an offer and an email.
Sending the email inside the booking transaction couples the API's latency to the provider and can
email about a change that then rolls back. Sending it after commit can lose it if the process dies.

## Options

1. **Send inline** after commit. Simple; loses events on crashes.
2. **A message broker** (RabbitMQ, SQS) plus a worker. Reliable, but more infrastructure and still
   a dual write unless combined with an outbox.
3. **Transactional outbox in PostgreSQL**: the use case inserts an `outbox_events` row in its own
   transaction; a dispatcher claims due rows with `FOR UPDATE SKIP LOCKED`, processes them and
   marks them done, with retries and backoff.

## Decision

Option 3. The dispatcher (`backend/app/core/outbox.py`) runs inside the API process: it starts with
the app, polls every 5 s and is also woken right after a commit that wrote events.

- **Claiming:** rows are claimed through the `SECURITY DEFINER` function `app_claim_outbox`, which
  sees every studio. Each event is then handled under its own studio's RLS context, inside a
  savepoint.
- **Failures:** retried with exponential backoff, and marked failed after the last attempt.
- **Handlers** are idempotent by event id: notifications, emails, waitlist offers.
- **Offers** are created by the same transaction as the cancellation that freed the seat. The outbox
  only delivers the news.

## Consequences

- No lost or phantom emails; the waitlist is never ahead of or behind the bookings.
- `test_two_dispatchers_process_each_event_once` runs two dispatchers in parallel; every event is
  processed exactly once. `test_outbox_retries_with_backoff_then_fails` covers failures.
- One process means no separate worker on the free plan. Scaling to several instances needs no
  change: `SKIP LOCKED` lets them share the queue.
- When the instance sleeps, events wait; the GitHub cron (ADR 0008) wakes it.
