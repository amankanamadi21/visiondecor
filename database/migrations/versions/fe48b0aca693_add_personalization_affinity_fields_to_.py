"""add personalization affinity fields to user_preferences

Revision ID: fe48b0aca693
Revises: 5219def286a1
Create Date: 2026-10-28 10:50:22.034224

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fe48b0aca693'
down_revision: Union[str, None] = '5219def286a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column("style_affinity", sa.dialects.postgresql.JSONB(), nullable=False, server_default="{}"),
    )
    op.add_column(
        "user_preferences",
        sa.Column("category_affinity", sa.dialects.postgresql.JSONB(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "category_affinity")
    op.drop_column("user_preferences", "style_affinity")
