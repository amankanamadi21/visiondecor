"""add regenerate_visualization job stage enum value

Revision ID: b2c3d4e5f6a7
Revises: a1c2d3e4f5a6
Create Date: 2026-10-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLAlchemy's Enum type stores the Python member's NAME, not its
    # .value (see dae5fd7e07e8's fix for GENERATE_DESIGN) — uppercase here
    # to match that convention from the start.
    op.execute("ALTER TYPE job_stage ADD VALUE IF NOT EXISTS 'REGENERATE_VISUALIZATION'")


def downgrade() -> None:
    # PostgreSQL does not support removing a value from an enum type.
    pass
