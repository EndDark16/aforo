"""Core schema: tenants, identity, catalog, credits, bookings, waitlist, outbox, audit.

Revision ID: 0001
Revises:
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

from app.core.sqlscript import split_sql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE = r"""
CREATE EXTENSION IF NOT EXISTS citext;

CREATE TYPE member_role AS ENUM ('owner', 'coach', 'client');
CREATE TYPE session_status AS ENUM ('scheduled', 'cancelled', 'completed');
CREATE TYPE payment_method AS ENUM ('cash', 'transfer', 'nequi', 'other');
CREATE TYPE ledger_reason AS ENUM (
    'purchase', 'booking', 'refund', 'refund_skipped_expired', 'no_show',
    'expire', 'studio_cancel_refund', 'adjustment'
);
CREATE TYPE booking_status AS ENUM (
    'confirmed', 'cancelled', 'cancelled_late', 'cancelled_by_studio', 'attended', 'no_show'
);
CREATE TYPE booking_source AS ENUM ('direct', 'waitlist');
CREATE TYPE waitlist_status AS ENUM ('waiting', 'offered', 'accepted', 'expired', 'left');
CREATE TYPE notification_status AS ENUM ('stored', 'sent', 'failed');

CREATE FUNCTION set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE TABLE studios (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (length(name) BETWEEN 2 AND 120),
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]{3,40}$'),
    timezone text NOT NULL DEFAULT 'America/Bogota',
    policies jsonb NOT NULL DEFAULT '{}'::jsonb,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email citext NOT NULL UNIQUE CHECK (length(email) <= 254),
    password_hash text NOT NULL,
    full_name text NOT NULL CHECK (length(full_name) BETWEEN 2 AND 120),
    phone text CHECK (phone IS NULL OR length(phone) <= 30),
    must_change_password boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE studio_members (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    user_id uuid NOT NULL REFERENCES users(id),
    role member_role NOT NULL,
    blocked_until timestamptz,
    active boolean NOT NULL DEFAULT true,
    is_demo boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (studio_id, user_id)
);
CREATE INDEX ix_studio_members_studio ON studio_members (studio_id, role);
CREATE INDEX ix_studio_members_user ON studio_members (user_id);

CREATE TABLE refresh_tokens (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    user_id uuid NOT NULL REFERENCES users(id),
    token_hash text NOT NULL UNIQUE,
    family_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    replaced_by uuid REFERENCES refresh_tokens(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_refresh_tokens_studio ON refresh_tokens (studio_id);
CREATE INDEX ix_refresh_tokens_family ON refresh_tokens (family_id);

CREATE TABLE class_types (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    name text NOT NULL CHECK (length(name) BETWEEN 2 AND 80),
    description text CHECK (description IS NULL OR length(description) <= 1000),
    default_capacity integer NOT NULL CHECK (default_capacity > 0 AND default_capacity <= 500),
    duration_min integer NOT NULL CHECK (duration_min BETWEEN 15 AND 240),
    color text NOT NULL DEFAULT '#0f766e' CHECK (color ~ '^#[0-9a-fA-F]{6}$'),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_class_types_studio ON class_types (studio_id);

CREATE TABLE schedule_templates (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    class_type_id uuid NOT NULL REFERENCES class_types(id),
    weekday smallint NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    start_time time NOT NULL,
    coach_id uuid REFERENCES users(id),
    capacity integer NOT NULL CHECK (capacity > 0 AND capacity <= 500),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_schedule_templates_studio ON schedule_templates (studio_id);

CREATE TABLE class_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    class_type_id uuid NOT NULL REFERENCES class_types(id),
    template_id uuid REFERENCES schedule_templates(id),
    coach_id uuid REFERENCES users(id),
    starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL,
    capacity integer NOT NULL CHECK (capacity > 0 AND capacity <= 500),
    booked_count integer NOT NULL DEFAULT 0,
    status session_status NOT NULL DEFAULT 'scheduled',
    attendance_taken boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_sessions_booked CHECK (booked_count >= 0 AND booked_count <= capacity),
    CONSTRAINT ck_sessions_time CHECK (ends_at > starts_at),
    CONSTRAINT uq_sessions_template_start UNIQUE (template_id, starts_at)
);
CREATE INDEX ix_class_sessions_studio_start ON class_sessions (studio_id, starts_at);
CREATE INDEX ix_class_sessions_open ON class_sessions (ends_at) WHERE status = 'scheduled';

CREATE TABLE packages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    name text NOT NULL CHECK (length(name) BETWEEN 2 AND 80),
    credits integer NOT NULL CHECK (credits > 0 AND credits <= 500),
    validity_days integer NOT NULL CHECK (validity_days > 0 AND validity_days <= 730),
    price_cop bigint NOT NULL CHECK (price_cop >= 0),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_packages_studio ON packages (studio_id);

CREATE TABLE purchases (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    client_id uuid NOT NULL REFERENCES users(id),
    package_id uuid NOT NULL REFERENCES packages(id),
    amount_cop bigint NOT NULL CHECK (amount_cop >= 0),
    method payment_method NOT NULL,
    sold_by uuid NOT NULL REFERENCES users(id),
    note text CHECK (note IS NULL OR length(note) <= 500),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_purchases_studio_created ON purchases (studio_id, created_at);
CREATE INDEX ix_purchases_client ON purchases (studio_id, client_id);

CREATE TABLE credit_lots (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    client_id uuid NOT NULL REFERENCES users(id),
    purchase_id uuid REFERENCES purchases(id),
    granted integer NOT NULL CHECK (granted > 0),
    remaining integer NOT NULL,
    expires_at timestamptz NOT NULL,
    reminder_sent_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_lots_remaining CHECK (remaining >= 0 AND remaining <= granted)
);
CREATE INDEX ix_credit_lots_client_expiry ON credit_lots (studio_id, client_id, expires_at);
CREATE INDEX ix_credit_lots_live ON credit_lots (expires_at) WHERE remaining > 0;

CREATE TABLE bookings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    session_id uuid NOT NULL REFERENCES class_sessions(id),
    client_id uuid NOT NULL REFERENCES users(id),
    lot_id uuid NOT NULL REFERENCES credit_lots(id),
    status booking_status NOT NULL DEFAULT 'confirmed',
    source booking_source NOT NULL DEFAULT 'direct',
    cancelled_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_bookings_active ON bookings (session_id, client_id) WHERE status = 'confirmed';
CREATE INDEX ix_bookings_studio_client ON bookings (studio_id, client_id, created_at);
CREATE INDEX ix_bookings_session ON bookings (session_id, status);

CREATE TABLE credit_ledger (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    studio_id uuid NOT NULL REFERENCES studios(id),
    client_id uuid NOT NULL REFERENCES users(id),
    lot_id uuid NOT NULL REFERENCES credit_lots(id),
    delta integer NOT NULL,
    reason ledger_reason NOT NULL,
    booking_id uuid REFERENCES bookings(id),
    actor_id uuid REFERENCES users(id),
    note text CHECK (note IS NULL OR length(note) <= 500),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_credit_ledger_client ON credit_ledger (studio_id, client_id, created_at);

CREATE TABLE waitlist_entries (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    session_id uuid NOT NULL REFERENCES class_sessions(id),
    client_id uuid NOT NULL REFERENCES users(id),
    position integer NOT NULL CHECK (position > 0),
    status waitlist_status NOT NULL DEFAULT 'waiting',
    offer_expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_waitlist_offer CHECK (status <> 'offered' OR offer_expires_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_waitlist_active ON waitlist_entries (session_id, client_id)
    WHERE status IN ('waiting', 'offered');
CREATE INDEX ix_waitlist_queue ON waitlist_entries (session_id, status, position);
CREATE INDEX ix_waitlist_studio ON waitlist_entries (studio_id);
CREATE INDEX ix_waitlist_offers ON waitlist_entries (offer_expires_at) WHERE status = 'offered';

CREATE TABLE idempotency_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    user_id uuid NOT NULL REFERENCES users(id),
    key uuid NOT NULL,
    request_hash text NOT NULL,
    status_code integer,
    response_body jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (studio_id, user_id, key)
);
CREATE INDEX ix_idempotency_created ON idempotency_keys (created_at);

CREATE TABLE outbox_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    studio_id uuid NOT NULL REFERENCES studios(id),
    type text NOT NULL,
    payload jsonb NOT NULL,
    available_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    failed_at timestamptz,
    attempts integer NOT NULL DEFAULT 0,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_outbox_pending ON outbox_events (available_at)
    WHERE processed_at IS NULL AND failed_at IS NULL;
CREATE INDEX ix_outbox_studio ON outbox_events (studio_id);

CREATE TABLE notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    studio_id uuid NOT NULL REFERENCES studios(id),
    user_id uuid NOT NULL REFERENCES users(id),
    channel text NOT NULL DEFAULT 'email' CHECK (channel = 'email'),
    template text NOT NULL,
    subject text NOT NULL,
    body_text text NOT NULL,
    body_html text NOT NULL,
    status notification_status NOT NULL DEFAULT 'stored',
    sent_at timestamptz,
    event_id uuid REFERENCES outbox_events(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_notifications_event_user UNIQUE (event_id, user_id)
);
CREATE INDEX ix_notifications_user ON notifications (studio_id, user_id, created_at DESC);

CREATE TABLE audit_log (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    studio_id uuid NOT NULL REFERENCES studios(id),
    actor_id uuid REFERENCES users(id),
    action text NOT NULL,
    entity text NOT NULL,
    entity_id uuid,
    before jsonb,
    after jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_studio_created ON audit_log (studio_id, created_at DESC, id DESC);

CREATE TABLE job_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
    items integer NOT NULL DEFAULT 0,
    error text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_job_runs_name ON job_runs (name, started_at DESC);
"""

_UPDATED_AT_TABLES = (
    "studios",
    "users",
    "studio_members",
    "class_types",
    "schedule_templates",
    "class_sessions",
    "packages",
    "credit_lots",
    "bookings",
    "waitlist_entries",
)

DOWNGRADE = r"""
DROP TABLE IF EXISTS job_runs, audit_log, notifications, outbox_events, idempotency_keys,
    waitlist_entries, credit_ledger, bookings, credit_lots, purchases, packages,
    class_sessions, schedule_templates, class_types, refresh_tokens, studio_members,
    users, studios CASCADE;
DROP FUNCTION IF EXISTS set_updated_at();
DROP TYPE IF EXISTS notification_status, waitlist_status, booking_source, booking_status,
    ledger_reason, payment_method, session_status, member_role;
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE):
        op.execute(statement)
    for table in _UPDATED_AT_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE):
        op.execute(statement)
