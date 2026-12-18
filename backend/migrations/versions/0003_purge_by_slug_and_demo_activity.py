"""Purge a fixed-slug tenant (demo or production E2E) and count recent demo activity.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path

from alembic import op

from app.core.sqlscript import split_sql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "aforo_app"

FUNCTIONS = """
-- Wipes one of the two throwaway tenants (and users that only belong to it). Any other slug is
-- refused, so the application role can never purge a real studio through this function.
CREATE FUNCTION app_purge_studio(p_slug text)
RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_studio uuid;
    v_users uuid[];
BEGIN
    IF p_slug NOT IN ('pulso-demo', 'e2e-smoke') THEN
        RAISE EXCEPTION 'refusing to purge studio %', p_slug USING ERRCODE = 'insufficient_privilege';
    END IF;
    SELECT id INTO v_studio FROM studios WHERE slug = p_slug;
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

CREATE OR REPLACE FUNCTION app_purge_demo_studio()
RETURNS integer
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT app_purge_studio('pulso-demo')
$$;

-- Rows that people (not sweeps) created in the demo tenant since a moment. The production E2E
-- run uses it to prove that it never touched the public demo.
CREATE FUNCTION app_demo_activity(p_since timestamptz)
RETURNS TABLE (kind text, n bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    WITH demo AS (SELECT id, created_at FROM studios WHERE slug = 'pulso-demo')
    SELECT 'studio_recreated', count(*) FROM demo WHERE created_at >= p_since
    UNION ALL SELECT 'members', count(*) FROM studio_members, demo
        WHERE studio_id = demo.id AND studio_members.created_at >= p_since
    UNION ALL SELECT 'refresh_tokens', count(*) FROM refresh_tokens, demo
        WHERE studio_id = demo.id AND refresh_tokens.created_at >= p_since
    UNION ALL SELECT 'purchases', count(*) FROM purchases, demo
        WHERE studio_id = demo.id AND purchases.created_at >= p_since
    UNION ALL SELECT 'credit_lots', count(*) FROM credit_lots, demo
        WHERE studio_id = demo.id AND credit_lots.created_at >= p_since
    UNION ALL SELECT 'bookings', count(*) FROM bookings, demo
        WHERE studio_id = demo.id AND bookings.created_at >= p_since
    UNION ALL SELECT 'waitlist_entries', count(*) FROM waitlist_entries, demo
        WHERE studio_id = demo.id AND waitlist_entries.created_at >= p_since
    UNION ALL SELECT 'idempotency_keys', count(*) FROM idempotency_keys, demo
        WHERE studio_id = demo.id AND idempotency_keys.created_at >= p_since
    UNION ALL SELECT 'audit_by_people', count(*) FROM audit_log, demo
        WHERE studio_id = demo.id AND audit_log.created_at >= p_since AND actor_id IS NOT NULL
$$;
"""


def _original_demo_purge() -> str:
    """The app_purge_demo_studio() definition from 0002, so a downgrade restores it exactly."""
    spec = importlib.util.spec_from_file_location("rev0002", Path(__file__).with_name("0002_rls_roles_functions.py"))
    if spec is None or spec.loader is None:  # pragma: no cover - the file ships with this one
        raise RuntimeError("migration 0002 not found")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for statement in split_sql(module.FUNCTIONS):
        if "FUNCTION app_purge_demo_studio()" in statement:
            return str(statement)
    raise RuntimeError("app_purge_demo_studio() is not defined in 0002")  # pragma: no cover


def upgrade() -> None:
    # The old plpgsql body is replaced by a SQL wrapper; dropping first avoids a language clash.
    op.execute("DROP FUNCTION app_purge_demo_studio()")
    for statement in split_sql(FUNCTIONS):
        op.execute(statement)
    for fn in ("app_purge_studio(text)", "app_purge_demo_studio()", "app_demo_activity(timestamptz)"):
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_demo_activity(timestamptz)")
    op.execute("DROP FUNCTION IF EXISTS app_purge_demo_studio()")
    op.execute("DROP FUNCTION IF EXISTS app_purge_studio(text)")
    op.execute(_original_demo_purge())
