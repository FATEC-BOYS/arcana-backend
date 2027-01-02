"""Charts keep only what was calculated: the drawing is made by the press."""

from alembic import op

revision = "0012_charts_without_drawing"
down_revision = "0011_administration"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "UPDATE birth_charts SET data = (data::jsonb - 'svg')::json "
        "WHERE jsonb_exists(data::jsonb, 'svg')"
    )


def downgrade():
    """The old drawings came from the same data, and nothing needs them."""
