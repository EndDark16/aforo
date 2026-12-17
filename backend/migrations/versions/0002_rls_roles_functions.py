"""Application role, grants, forced Row Level Security and SECURITY DEFINER helpers.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

from app.core.sqlscript import split_sql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "aforo_app"

# Tables scoped by studio_id. Every one gets ENABLE + FORCE RLS.
TENANT_TABLES = (
    "studio_members",
    "refresh_tokens",
    "class_types",
    "schedule_templates",
    "class_sessions",
    "packages",
    "purchases",
    "credit_lots",
    "bookings",
    "credit_ledger",
    "waitlist_entries",
    "outbox_events",
    "notifications",
    "audit_log",
    "idempotency_keys",
)

# Least privilege for the application role. Ledger and audit are append-only.
GRANTS = {
    "studios": "SELECT, INSERT, UPDATE",
    "users": "SELECT, INSERT, UPDATE",
    "studio_members": "SELECT, INSERT, UPDATE",
    "refresh_tokens": "SELECT, INSERT, UPDATE",
    "class_types": "SELECT, INSERT, UPDATE",
    "schedule_templates": "SELECT, INSERT, UPDATE",
    "class_sessions": "SELECT, INSERT, UPDATE",
    "packages": "SELECT, INSERT, UPDATE",
    "purchases": "SELECT, INSERT",
    "credit_lots": "SELECT, INSERT, UPDATE",
    "bookings": "SELECT, INSERT, UPDATE",
    "credit_ledger": "SELECT, INSERT",
    "waitlist_entries": "SELECT, INSERT, UPDATE",
    "idempotency_keys": "SELECT, INSERT, UPDATE, DELETE",
    "outbox_events": "SELECT, INSERT, UPDATE",
    "notifications": "SELECT, INSERT, UPDATE",
    "audit_log": "SELECT, INSERT",
    "job_runs": "SELECT, INSERT, UPDATE",
}

FUNCTIONS = r"""
CREATE FUNCTION app_current_studio() RETURNS uuid
LANGUAGE sql STABLE AS $$
    SELECT NULLIF(current_setting('app.studio_id', true), '')::uuid
$$;

-- Login and registration resolve a studio before any tenant context exists.
CREATE FUNCTION app_find_studio_by_slug(p_slug text)
RETURNS TABLE (id uuid, name text, timezone text, active boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.id, s.name, s.timezone, s.active FROM studios s WHERE s.slug = lower(p_slug)
$$;

-- The refresh cookie only carries the opaque token; this reveals which tenant it belongs to.
CREATE FUNCTION app_find_refresh_token(p_hash text)
RETURNS TABLE (id uuid, studio_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT t.id, t.studio_id FROM refresh_tokens t WHERE t.token_hash = p_hash
$$;

-- Sweeps iterate studio by studio, pinning the tenant for each transaction.
CREATE FUNCTION app_active_studio_ids()
RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.id FROM studios s WHERE s.active ORDER BY s.created_at
$$;

-- The outbox dispatcher claims due events across tenants. The row locks are held by
-- the calling transaction, so concurrent dispatchers never process the same event.
CREATE FUNCTION app_claim_outbox(p_limit integer, p_now timestamptz)
RETURNS TABLE (id uuid, studio_id uuid, type text, payload jsonb, attempts integer)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT e.id, e.studio_id, e.type, e.payload, e.attempts
    FROM outbox_events e
    -- New events are due at once; retries wait for the backoff computed with the app clock.
    WHERE e.processed_at IS NULL AND e.failed_at IS NULL AND (e.attempts = 0 OR e.available_at <= p_now)
    ORDER BY e.available_at, e.created_at
    LIMIT p_limit
    FOR UPDATE SKIP LOCKED
$$;

-- Wipes the public demo tenant (and users that only belong to it). The slug is fixed so
-- the application role can never purge a real studio through this function.
CREATE FUNCTION app_purge_demo_studio()
RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_studio uuid;
    v_users uuid[];
BEGIN
    SELECT id INTO v_studio FROM studios WHERE slug = 'pulso-demo';
    IF v_studio IS NULL THEN
        RETURN 0;
    END IF;
    SELECT coalesce(array_agg(m.user_id), '{}') INTO v_users
    FROM studio_members m
    WHERE m.studio_id = v_studio
      AND NOT EXISTS (
          SELECT 1 FROM studio_members o WHERE o.user_id = m.user_id AND o.studio_id <> v_studio
      );
    DELETE FROM idempotency_keys WHERE studio_id = v_studio;
    DELETE FROM notifications WHERE studio_id = v_studio;
    DELETE FROM outbox_events WHERE studio_id = v_studio;
    DELETE FROM audit_log WHERE studio_id = v_studio;
    DELETE FROM waitlist_entries WHERE studio_id = v_studio;
    DELETE FROM credit_ledger WHERE studio_id = v_studio;
    DELETE FROM bookings WHERE studio_id = v_studio;
    DELETE FROM credit_lots WHERE studio_id = v_studio;
    DELETE FROM purchases WHERE studio_id = v_studio;
    DELETE FROM packages WHERE studio_id = v_studio;
    DELETE FROM class_sessions WHERE studio_id = v_studio;
    DELETE FROM schedule_templates WHERE studio_id = v_studio;
    DELETE FROM class_types WHERE studio_id = v_studio;
    DELETE FROM refresh_tokens WHERE studio_id = v_studio;
    DELETE FROM studio_members WHERE studio_id = v_studio;
    DELETE FROM users WHERE id = ANY (v_users);
    DELETE FROM studios WHERE id = v_studio;
    RETURN 1;
END;
$$;
"""

FUNCTION_NAMES = (
    "app_find_studio_by_slug(text)",
    "app_find_refresh_token(text)",
    "app_active_studio_ids()",
    "app_claim_outbox(integer, timestamptz)",
    "app_purge_demo_studio()",
)


def upgrade() -> None:
    op.execute(
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOBYPASSRLS;
            END IF;
        END $$"""
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    for statement in split_sql(FUNCTIONS):
        op.execute(statement)
    op.execute(f"GRANT EXECUTE ON FUNCTION app_current_studio() TO {APP_ROLE}")
    for fn in FUNCTION_NAMES:
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {APP_ROLE}")

    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")

    # The migration role (table owner) keeps full access through an explicit policy, so
    # SECURITY DEFINER helpers and admin scripts work even where it lacks BYPASSRLS.
    for table in (*TENANT_TABLES, "studios"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""DO $$ BEGIN
                EXECUTE format('CREATE POLICY owner_all ON {table} TO %I USING (true) WITH CHECK (true)',
                               current_user);
            END $$"""
        )
    for table in TENANT_TABLES:
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} TO {APP_ROLE} "
            "USING (studio_id = app_current_studio()) "
            "WITH CHECK (studio_id = app_current_studio())"
        )
    op.execute(
        f"CREATE POLICY tenant_isolation ON studios TO {APP_ROLE} "
        "USING (id = app_current_studio()) WITH CHECK (id = app_current_studio())"
    )


def downgrade() -> None:
    for table in (*TENANT_TABLES, "studios"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"DROP POLICY IF EXISTS owner_all ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for table in GRANTS:
        op.execute(f"REVOKE ALL ON {table} FROM {APP_ROLE}")
    for fn in (*FUNCTION_NAMES, "app_current_studio()"):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
