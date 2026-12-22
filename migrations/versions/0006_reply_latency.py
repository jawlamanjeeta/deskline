"""Persist measured reply latency for archived workspace calls."""

from alembic import op

revision = "0006_reply_latency"
down_revision = "0005_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE conversation_reply_metrics (
            conversation_id uuid REFERENCES conversations(id) ON DELETE CASCADE,
            position integer CHECK (position >= 0),
            latency_ms integer NOT NULL CHECK (latency_ms BETWEEN 0 AND 3600000),
            PRIMARY KEY (conversation_id, position)
        )
    """)


def downgrade() -> None:
    op.drop_table("conversation_reply_metrics")
