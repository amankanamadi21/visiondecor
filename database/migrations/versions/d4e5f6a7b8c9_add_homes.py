"""add homes table and design_sessions.home_id (whole-home planning)

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-11 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "homes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("budget", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("preferred_style", sa.String(length=50), nullable=True),
        sa.Column("preferred_colors", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_homes_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_homes")),
    )
    op.create_index(op.f("ix_homes_user_id"), "homes", ["user_id"], unique=False)

    op.add_column("design_sessions", sa.Column("home_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_design_sessions_home_id"), "design_sessions", ["home_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_design_sessions_home_id_homes"), "design_sessions", "homes", ["home_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_design_sessions_home_id_homes"), "design_sessions", type_="foreignkey")
    op.drop_index(op.f("ix_design_sessions_home_id"), table_name="design_sessions")
    op.drop_column("design_sessions", "home_id")
    op.drop_index(op.f("ix_homes_user_id"), table_name="homes")
    op.drop_table("homes")
