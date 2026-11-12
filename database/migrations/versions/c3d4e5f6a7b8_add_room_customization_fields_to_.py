"""add room customization fields to design_sessions

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-09 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "design_sessions",
        sa.Column("keep_categories", sa.dialects.postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "design_sessions",
        sa.Column("replace_categories", sa.dialects.postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "design_sessions",
        sa.Column("reduce_crowding", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("design_sessions", "reduce_crowding")
    op.drop_column("design_sessions", "replace_categories")
    op.drop_column("design_sessions", "keep_categories")
