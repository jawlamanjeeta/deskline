"""Store business FAQs and searchable document excerpts."""

from alembic import op

revision = "0005_knowledge"
down_revision = "0004_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE knowledge_sources (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            kind text NOT NULL CHECK (kind IN ('faq', 'document')),
            title text NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, business_id)
        );
        CREATE INDEX knowledge_sources_business ON knowledge_sources (business_id, kind, updated_at DESC);
        CREATE TABLE knowledge_chunks (
            source_id uuid NOT NULL,
            business_id uuid NOT NULL,
            position integer NOT NULL,
            content text NOT NULL,
            terms tsvector NOT NULL,
            PRIMARY KEY (source_id, position),
            FOREIGN KEY (source_id, business_id) REFERENCES knowledge_sources(id, business_id) ON DELETE CASCADE
        );
        CREATE INDEX knowledge_chunks_business ON knowledge_chunks (business_id);
        CREATE INDEX knowledge_chunks_terms ON knowledge_chunks USING gin (terms);
    """)


def downgrade() -> None:
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_sources")
