"""Index latest Calendar sync status for the appointment list."""

from alembic import op

revision = "0003_calendar_status_index"
down_revision = "0002_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX calendar_outbox_appointment_latest ON calendar_outbox(appointment_id, id DESC)")


def downgrade() -> None:
    op.drop_index("calendar_outbox_appointment_latest", table_name="calendar_outbox")
