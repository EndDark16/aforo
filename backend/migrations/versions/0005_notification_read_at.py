"""When each inbox message was opened, for the unread marks in the navigation (audit I10).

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


def upgrade() -> None:
    op.execute("ALTER TABLE notifications ADD COLUMN read_at timestamptz")
    op.execute("CREATE INDEX ix_notifications_unread ON notifications (studio_id, user_id) WHERE read_at IS NULL")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_notifications_unread")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS read_at")
