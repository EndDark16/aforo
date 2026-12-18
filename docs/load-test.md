# Load test

200 simulated clients of one studio compete for the same 7 classes (12 seats each) for two minutes,
reading the calendar, booking, cancelling and checking their balance. The goal is to show that the
API stays fast under contention and that, however hard the clients race, **no class is oversold and
every credit adds up**.

## Setup

| | |
|---|---|
| Machine | AMD Ryzen 5 9600X (6 cores / 12 threads), 15 GB RAM, Windows 11 |
| Stack | `docker compose up db mailpit api`: Docker 29.9 (12 CPUs, 7.9 GB for the VM), PostgreSQL 16.16 (the suite was later moved to 18, the version Neon runs), the production API image (one Uvicorn process) |
| Load generator | Locust 2.48 on the same machine, [`backend/load/locustfile.py`](../backend/load/locustfile.py) |
| Command | `uv run locust -f load/locustfile.py --headless -u 200 -r 20 -t 2m --host http://localhost:8000` |
| Data | A fresh studio per run (created in `test_start`): 7 classes tomorrow, capacity 12, 84 seats; each user signs up and is sold a 20-credit package |
| Auth rate limit | Raised with `AUTH_RATE_LIMIT_PER_MINUTE` because all 200 users sign up from one IP |

Each user waits 0.5–2 s between actions, weighted: calendar 4, book a random class 4, list my bookings
and cancel one half the time 2, profile 1. A `409` with `SESSION_FULL`, `ALREADY_BOOKED` or `NO_CREDITS`
is the correct answer when a class is full, so it counts as a success; anything else (including any
5xx) is a failure.

## Results

Run on 2026-12-17. Times in milliseconds.

### Full run (ramp-up included)

| Endpoint | Requests | Failures | p50 | p95 | p99 | RPS |
|---|---:|---:|---:|---:|---:|---:|
| `GET /v1/bookings/me` | 3093 | 0 | 10 | 43 | 1300 | 26.0 |
| `GET /v1/me` | 1588 | 0 | 10 | 36 | 1400 | 13.4 |
| `GET /v1/sessions` | 6286 | 0 | 10 | 40 | 1400 | 52.9 |
| `POST /v1/auth/register` | 200 | 0 | 1100 | 2900 | 3400 | 1.7 |
| `POST /v1/bookings` | 6015 | 0 | 57 | 79 | 140 | 50.6 |
| `POST /v1/bookings/{id}/cancel` | 447 | 0 | 15 | 35 | 59 | 3.8 |
| `POST /v1/purchases` | 200 | 0 | 1100 | 2500 | 3000 | 1.7 |
| **All** | **17 829** | **0 (0 %)** | **16** | **97** | **1500** | **150.0** |

### Second run, statistics reset once all users were spawned (`--reset-stats`)

| Endpoint | Requests | Failures | p50 | p95 | p99 | RPS |
|---|---:|---:|---:|---:|---:|---:|
| `GET /v1/sessions` | 6251 | 0 | 11 | 48 | 1400 | 56.6 |
| `POST /v1/bookings` | 6013 | 0 | 57 | 88 | 180 | 54.5 |
| `POST /v1/bookings/{id}/cancel` | 497 | 0 | 16 | 52 | 210 | 4.5 |
| **All** | **17 491** | **0 (0 %)** | **17** | **81** | **1500** | **158.5** |

### Correctness after the runs

| Check | Run 1 | Run 2 |
|---|---|---|
| Booking attempts | 6 015 | 6 013 |
| Seats | 84 | 84 |
| Confirmed bookings at the end | 84 | 84 |
| Classes over capacity | **0** | **0** |
| `python -m scripts.admin verify-ledger` (every studio) | `Ledger OK` | `Ledger OK` |

All seven classes filled to exactly 12 and stayed there while thousands of booking attempts were
refused with `SESSION_FULL` / `ALREADY_BOOKED`; seats freed by the 447 (run 1) and 497 (run 2)
cancellations were taken again by other users and never pushed a class past capacity. The ledger
check confirms that every credit balance equals the sum of its lot movements.

## Reading the numbers

- **Booking under contention costs ~57 ms at p50 and under 90 ms at p95.** The booking is one
  transaction: a conditional `UPDATE … WHERE booked < capacity`, the oldest usable lot, the ledger
  row, the outbox event and the idempotency record ([ADR 0002](adr/0002-conditional-update-against-overbooking.md)).
- **The p99 of ~1.5 s is the sign-up burst, not the steady state.** Signing up and selling packages
  hash passwords and run several writes; 200 of them in the first ~15 s queue behind each other on a
  single Uvicorn process. Locust's cumulative history shows the aggregate p95 falling from 2.3 s at
  12 s to 100 ms at the end of the run, and the booking endpoint's p99 stays at 140–180 ms.
- **Throughput is ~150–160 requests/s on one process**, bounded by the think time of 200 users rather
  than by the server: CPU was not saturated after the ramp-up.

## Limits of this test

- Generator and server share one desktop machine, so absolute numbers are optimistic about network
  latency and pessimistic about CPU. The free Render instance (0.1 CPU, 512 MB) will be far slower;
  this test is about correctness under concurrency and a baseline, not production capacity.
- One studio and one IP. Tenant isolation under load is covered by the race tests in
  `backend/tests/concurrency/`, which run in CI.
