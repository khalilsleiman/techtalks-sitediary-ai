"""merge RBAC and contractor assignment migrations

Revision ID: 900aa94a02f8
Revises: d914ec327a50, f4c2a9d17b30
Create Date: 2026-12-21 02:21:29.174442

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "900aa94a02f8"
down_revision: str | Sequence[str] | None = ("d914ec327a50", "f4c2a9d17b30")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
