"""Create the tenant-scoped appointment and calendar outbox tables."""

from alembic import op

revision = "0001_appointments"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        CREATE TABLE businesses (
            id uuid PRIMARY KEY,
            slug text NOT NULL UNIQUE,
            name text NOT NULL,
            timezone text NOT NULL,
            slot_minutes integer NOT NULL CHECK (slot_minutes BETWEEN 5 AND 120)
        )
    """)
    op.execute("""
        CREATE TABLE services (
            business_id uuid REFERENCES businesses(id),
            slug text NOT NULL,
            name text NOT NULL,
            duration_minutes integer NOT NULL CHECK (duration_minutes BETWEEN 5 AND 480),
            PRIMARY KEY (business_id, slug)
        )
    """)
    op.execute("""
        CREATE TABLE resources (
            business_id uuid REFERENCES businesses(id),
            slug text NOT NULL,
            name text NOT NULL,
            PRIMARY KEY (business_id, slug)
        )
    """)
    op.execute("""
        CREATE TABLE working_hours (
            business_id uuid REFERENCES businesses(id),
            weekday integer CHECK (weekday BETWEEN 0 AND 6),
            opens_at time NOT NULL,
            closes_at time NOT NULL CHECK (opens_at < closes_at),
            PRIMARY KEY (business_id, weekday)
        )
    """)
    op.execute("""
        CREATE TABLE appointments (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES businesses(id),
            reference text NOT NULL UNIQUE,
            service_slug text NOT NULL,
            resource_slug text NOT NULL,
            customer_name text NOT NULL,
            starts_at timestamptz NOT NULL,
            ends_at timestamptz NOT NULL CHECK (starts_at < ends_at),
            cancelled_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (business_id, service_slug) REFERENCES services(business_id, slug),
            FOREIGN KEY (business_id, resource_slug) REFERENCES resources(business_id, slug),
            CONSTRAINT appointments_no_overlap EXCLUDE USING gist (
                business_id WITH =, resource_slug WITH =,
                tstzrange(starts_at, ends_at, '[)') WITH &&
            ) WHERE (cancelled_at IS NULL)
        )
    """)
    op.execute("CREATE INDEX appointments_business_start ON appointments(business_id, starts_at)")
    op.execute("""
        CREATE TABLE appointment_requests (
            business_id uuid REFERENCES businesses(id),
            request_key text,
            fingerprint text NOT NULL,
            response jsonb,
            PRIMARY KEY (business_id, request_key)
        )
    """)
    op.execute("""
        CREATE TABLE calendar_outbox (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            appointment_id uuid NOT NULL REFERENCES appointments(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            available_at timestamptz NOT NULL DEFAULT now(),
            attempts integer NOT NULL DEFAULT 0,
            completed_at timestamptz,
            last_error text
        )
    """)
    op.execute("""
        CREATE INDEX calendar_outbox_pending ON calendar_outbox(appointment_id, id)
        WHERE completed_at IS NULL
    """)


def downgrade() -> None:
    for name in (
        "calendar_outbox", "appointment_requests", "appointments", "working_hours",
        "resources", "services", "businesses",
    ):
        op.drop_table(name)
