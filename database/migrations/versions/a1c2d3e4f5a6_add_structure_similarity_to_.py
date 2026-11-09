"""add structure_similarity to visualizations

Revision ID: a1c2d3e4f5a6
Revises: fe48b0aca693
Create Date: 2026-10-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c2d3e4f5a6'
down_revision: Union[str, None] = 'fe48b0aca693'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("visualizations", sa.Column("structure_similarity", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("visualizations", "structure_similarity")
