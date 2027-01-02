"""One major arcana per person and night: the path of the nameless card."""

import sqlalchemy as sa
from alembic import op

revision = "0006_encounters"
down_revision = "0005_agent_telemetry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "encounters",
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("card_id", sa.String(40), primary_key=True),
        sa.Column("night", sa.String(10), nullable=False),
        sa.Column("words", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "night", name="uq_encounter_night"),
    )


def downgrade():
    op.drop_table("encounters")
