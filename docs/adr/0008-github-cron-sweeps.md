# 0008. Sweeps triggered by GitHub Actions cron

**Status:** accepted

## Context

Several rules depend on time:

- waitlist offers expire;
- classes close a while after they end (ADR 0009);
- credits expire, and clients get a reminder before that happens;
- idempotency keys are purged after 24 h.

The free Render instance sleeps after 15 minutes without traffic, so an in-process scheduler would
sleep with it, and Render cron jobs are not free.

## Options

1. **In-process scheduler** (APScheduler). Free, but stops when the instance sleeps.
2. **Render cron job** or a separate worker. Reliable, but paid.
3. **External cron calling protected HTTP endpoints**: GitHub Actions `schedule`, which is free for
   public repositories.

## Decision

Option 3. `.github/workflows/jobs.yml` calls `POST /internal/jobs/<name>` with an `X-Jobs-Secret`
header (compared in constant time):

- **Every 10 minutes during studio hours** (05:00–22:59 Bogotá): `expire-offers` and
  `close-sessions`.
- **Daily:** `expire-credits`, `credit-expiry-reminders` and `purge-idempotency`.

Each job:

- is **idempotent** and processes rows in batches locked with `SKIP LOCKED`, so overlapping runs
  are safe;
- **records itself** in `job_runs` (start, end, status, items, error), which owners can see;
- **wakes the instance**: curl retries with long timeouts cover the cold start.

The nightly demo reset is the exception: it is not idempotent (it purges and re-seeds the demo
tenant through the real services, which takes minutes against Neon), so it holds a Postgres
advisory lock and a concurrent call gets `409`. The workflow wakes the API with `GET /health` first
and then sends a single `POST` with a long timeout and no retries.

Reads never depend on a sweep having run: an offer past `offer_expires_at` is treated as expired
immediately, and an expired lot is not spendable, before any sweep marks it.

## Consequences

- No paid infrastructure, and jobs are visible in the Actions tab and in `job_runs`.
- GitHub may delay scheduled runs by several minutes; every rule tolerates that because reads apply
  the deadlines themselves.
- GitHub disables schedules after 60 days without repository activity; the README lists this
  limitation.
