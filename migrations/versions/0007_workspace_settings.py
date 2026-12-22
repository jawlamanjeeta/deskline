"""Store notification preferences and the workspace transcript retention policy."""

from alembic import op

revision = "0007_workspace_settings"
down_revision = "0006_reply_latency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE account_users ADD COLUMN notify_appointments boolean NOT NULL DEFAULT true,
            ADD COLUMN notify_call_failures boolean NOT NULL DEFAULT true;
        ALTER TABLE businesses ADD COLUMN transcript_retention_days integer
            CHECK (transcript_retention_days IN (7, 30, 90));
        ALTER TABLE conversations ADD COLUMN transcript_purged boolean NOT NULL DEFAULT false;
        CREATE INDEX conversations_retention_due ON conversations (business_id, ended_at)
            WHERE NOT transcript_purged;
    """)


def downgrade() -> None:
    op.drop_index("conversations_retention_due", table_name="conversations")
    op.drop_column("conversations", "transcript_purged")
    op.drop_column("businesses", "transcript_retention_days")
    op.drop_column("account_users", "notify_call_failures")
    op.drop_column("account_users", "notify_appointments")
