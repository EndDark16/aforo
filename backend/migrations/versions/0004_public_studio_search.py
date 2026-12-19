"""Public studio search for the sign-in page, and the membership count behind owner password resets.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18
"""

from collections.abc import Sequence

from alembic import op

from app.core.sqlscript import split_sql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "aforo_app"

FUNCTIONS = r"""
-- Anyone can look a studio up by name on the sign-in page. Only the public name and slug of
-- active studios come out, never the throwaway E2E tenant, at most p_limit rows.
CREATE FUNCTION app_search_studios(p_query text, p_limit integer)
RETURNS TABLE (name text, slug text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.name, s.slug FROM studios s
    WHERE s.active AND s.slug <> 'e2e-smoke'
      AND (s.name ILIKE '%' || p_query || '%' ESCAPE '\' OR s.slug ILIKE p_query || '%' ESCAPE '\')
    ORDER BY (s.slug = lower(p_query)) DESC, length(s.name), s.name
    LIMIT least(greatest(p_limit, 1), 10)
$$;

-- An account can belong to several studios. An owner may reset a password only when the person
-- belongs to their studio alone; RLS hides other memberships, so this counts them.
CREATE FUNCTION app_user_studio_count(p_user uuid)
RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT count(*)::integer FROM studio_members WHERE user_id = p_user
$$;
"""

SIGNATURES = ("app_search_studios(text, integer)", "app_user_studio_count(uuid)")


def upgrade() -> None:
    for statement in split_sql(FUNCTIONS):
        op.execute(statement)
    for fn in SIGNATURES:
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {APP_ROLE}")


def downgrade() -> None:
    for fn in SIGNATURES:
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
