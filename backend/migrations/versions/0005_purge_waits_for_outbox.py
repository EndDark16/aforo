"""The studio purge waits for an outbox batch in progress instead of failing on its notifications.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-19
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE = r"""
CREATE OR REPLACE FUNCTION app_purge_studio(p_slug text)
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
    -- Wait for any outbox batch handling this studio's events: it may still insert notifications
    -- that point at them, which would make deleting the events fail.
    PERFORM 1 FROM outbox_events WHERE studio_id = v_studio FOR UPDATE;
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

DOWNGRADE = r"""
CREATE OR REPLACE FUNCTION app_purge_studio(p_slug text)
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
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
