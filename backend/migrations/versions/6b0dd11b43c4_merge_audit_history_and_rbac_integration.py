"""merge audit history and RBAC integration

Revision ID: 6b0dd11b43c4
Revises: 900aa94a02f8, a9f24a054cc8
Create Date: 2026-12-23 14:16:29.172702

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "6b0dd11b43c4"
down_revision: str | Sequence[str] | None = ("900aa94a02f8", "a9f24a054cc8")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
