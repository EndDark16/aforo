# 0001. Modular monolith

**Status:** accepted

## Context

Aforo has a dozen business areas (identity, studios, catalog, credits, bookings, waitlist, attendance,
reports, notifications, audit, jobs, demo) that share one database and must change together inside
one transaction: booking a class touches the session, a credit lot, the ledger, the outbox and the
idempotency record. It is built and run by one person on free hosting (one Render instance).

## Options

1. **Microservices** per area. Independent deploys, but a booking becomes a distributed transaction
   (saga) and free hosting cannot run many services.
2. **A layered monolith** (`routers/`, `services/`, `models/`). Simple, but any file can import any
   other and the business areas blur.
3. **A modular monolith**: one deployable app, one database, code grouped by business module with a
   fixed internal shape and explicit rules about who may import whom.

## Decision

Option 3. Every module in `backend/app/modules/<name>/` has the same files:

- `domain.py`: pure rules, no I/O, 100 % covered.
- `repository.py`: SQL for that module's tables.
- `service.py`: use cases; opens the unit of work.
- `schemas.py`: Pydantic models for the API.
- `api.py`: the FastAPI router.

Shared infrastructure (database, tenancy, idempotency, outbox, errors, security) lives in
`app/core/`.

A module may call another module's `service` or `repository`, never its `api`. `core` imports no
module. Cross-module side effects that can happen later (emails, notifications) go through the
outbox instead of direct calls.

## Consequences

- A booking is one local ACID transaction, which ADR 0002–0005 rely on.
- Pure `domain.py` files make the business rules easy to test exhaustively.
- One deploy, one process, one connection pool: fits the free tier.
- Boundaries are kept by convention and review, not by the runtime. A module could be extracted
  later because its tables and SQL are already grouped.
