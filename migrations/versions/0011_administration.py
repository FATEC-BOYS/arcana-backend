"""The second factor of who runs the house, and the record of what was seen."""

import sqlalchemy as sa
from alembic import op

revision = "0011_administration"
down_revision = "0010_daily_tallies"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("auth_sessions", sa.Column("admin_until", sa.Integer(), nullable=True))
    op.create_table(
        "second_factors",
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("turn", sa.Integer(), nullable=False),
        sa.Column("last_step", sa.BigInteger(), nullable=False),
        sa.Column("recovery", sa.JSON(), nullable=False),
        sa.Column("confirmed_at", sa.Integer(), nullable=True),
    )
    op.create_table(
        "admin_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("at", sa.Integer(), nullable=False),
    )
    op.create_index("ix_admin_entries_at", "admin_entries", ["at"])


def downgrade():
    op.drop_table("admin_entries")
    op.drop_table("second_factors")
    op.drop_column("auth_sessions", "admin_until")
