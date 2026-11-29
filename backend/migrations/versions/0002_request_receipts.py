"""Use the TDD's shared write receipt table for project and area creates."""

from alembic import op

revision = "0002_request_receipts"
down_revision = "0001_project_foundation"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE request_receipts (
            actor_id uuid NOT NULL REFERENCES users(id),
            request_id uuid NOT NULL,
            payload_hash text NOT NULL,
            result jsonb NOT NULL,
            PRIMARY KEY (actor_id, request_id)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE request_receipts")
