"""Add accounts, revocable sessions, password recovery, and business memberships."""

from alembic import op

revision = "0002_accounts"
down_revision = "0001_appointments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE account_users (
            id uuid PRIMARY KEY,
            email text NOT NULL UNIQUE,
            display_name text NOT NULL,
            password_hash text NOT NULL
        )
    """)
    for table in ("account_sessions", "password_resets"):
        op.execute(f"""
            CREATE TABLE {table} (
                token_hash text PRIMARY KEY,
                user_id uuid NOT NULL REFERENCES account_users(id) ON DELETE CASCADE,
                expires_at timestamptz NOT NULL
            )
        """)
        op.execute(f"CREATE INDEX {table}_user ON {table}(user_id)")
    op.execute("""
        CREATE TABLE business_memberships (
            user_id uuid NOT NULL REFERENCES account_users(id) ON DELETE CASCADE,
            business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            PRIMARY KEY (user_id, business_id)
        )
    """)
    op.execute("""
        CREATE TABLE account_rate_limits (
            bucket text PRIMARY KEY,
            attempts integer NOT NULL,
            expires_at timestamptz NOT NULL
        )
    """)


def downgrade() -> None:
    for table in ("account_rate_limits", "business_memberships", "password_resets", "account_sessions", "account_users"):
        op.drop_table(table)
