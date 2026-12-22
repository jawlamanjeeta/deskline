"""Store completed workspace calls, transcript messages, and tool activity."""

from alembic import op

revision = "0004_conversations"
down_revision = "0003_calendar_status_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE conversations (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            started_at timestamptz NOT NULL,
            ended_at timestamptz NOT NULL CHECK (ended_at >= started_at),
            status text NOT NULL CHECK (status IN ('completed', 'failed', 'interrupted')),
            transcript_truncated boolean NOT NULL,
            tool_log_truncated boolean NOT NULL
        );
        CREATE INDEX conversations_business_recent ON conversations (business_id, started_at DESC, id DESC);
        CREATE TABLE conversation_messages (
            conversation_id uuid REFERENCES conversations(id) ON DELETE CASCADE,
            position integer,
            recorded_at timestamptz NOT NULL,
            role text NOT NULL CHECK (role IN ('user', 'assistant')),
            content text NOT NULL,
            interrupted boolean NOT NULL,
            PRIMARY KEY (conversation_id, position)
        );
        CREATE TABLE conversation_tools (
            conversation_id uuid REFERENCES conversations(id) ON DELETE CASCADE,
            position integer,
            recorded_at timestamptz NOT NULL,
            name text NOT NULL,
            status text NOT NULL CHECK (status IN ('finished', 'failed')),
            PRIMARY KEY (conversation_id, position)
        );
    """)


def downgrade() -> None:
    op.drop_table("conversation_tools")
    op.drop_table("conversation_messages")
    op.drop_table("conversations")
