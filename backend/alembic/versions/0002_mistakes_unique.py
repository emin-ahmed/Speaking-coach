"""unique notebook entry per (user, language, normalized text)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04 23:30:00
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_mistakes_user_language_normalized",
        "mistakes",
        ["user_id", "language", "normalized"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_mistakes_user_language_normalized", table_name="mistakes")
