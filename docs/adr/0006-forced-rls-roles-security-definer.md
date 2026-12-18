# 0006. Forced RLS, roles and SECURITY DEFINER functions

**Status:** accepted

## Context

Many studios share one database. One forgotten `WHERE studio_id = …` would leak one studio's clients
to another. Isolation must hold even when application code is wrong.

## Options

1. **`WHERE studio_id` in every query.** Relies entirely on discipline.
2. **Schema or database per tenant.** Strong isolation, but heavy migrations and connections, and
   a poor fit for the free Neon tier.
3. **Row-level security** on every tenant table, with the tenant pinned per transaction.

## Decision

Option 3, hardened (`migrations/versions/0002_rls_roles_functions.py`):

- **Roles:** the API connects as `aforo_app`, which owns nothing and has no `BYPASSRLS`. Migrations
  run as the owner role.
- **Forced RLS:** every tenant table has `ENABLE` and `FORCE ROW LEVEL SECURITY`, so even the owner
  is filtered unless an explicit owner policy applies.
- **Policy:** `studio_id = app_current_studio()`, which reads
  `current_setting('app.studio_id', true)`. The unit of work sets it with
  `set_config(…, true)` (transaction-local), so a pooled connection never carries a tenant over.
- **No context, no rows:** reads return nothing and writes fail the `WITH CHECK`.
- **Crossing tenants on purpose** goes only through narrow `SECURITY DEFINER` functions with a fixed
  `search_path`:
  - `app_find_studio_by_slug` (login),
  - `app_find_refresh_token`,
  - `app_active_studio_ids` (sweeps),
  - `app_claim_outbox`,
  - `app_purge_demo_studio`.

## Consequences

- Rule 11 tests in `backend/tests/isolation/test_tenant_isolation.py`:
  - every tenant table hides the other studio's rows;
  - nothing is visible without a tenant;
  - cross-tenant writes are rejected;
  - **every route** is called with another studio's ids and must answer 404/403;
  - the app role cannot disable RLS.
- The Playwright suite checks the same from the browser.
- Each request pays one `set_config` call; negligible.
- Admin scripts that need every studio use the owner connection deliberately.
