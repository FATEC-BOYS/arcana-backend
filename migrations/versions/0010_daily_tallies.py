"""Numbers of each day, which stay when an account is deleted."""

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings

revision = "0010_daily_tallies"
down_revision = "0009_order_access"
branch_labels = None
depends_on = None

DAY = "to_char(to_timestamp(created_at) AT TIME ZONE '{}', 'YYYY-MM-DD')"


def upgrade():
    # The same day that the new numbers use. The settings only accept the name of a real zone.
    day = DAY.format(get_settings().report_timezone)
    op.create_table(
        "daily_tallies",
        sa.Column("day", sa.String(10), primary_key=True),
        sa.Column("name", sa.String(160), primary_key=True),
        sa.Column("count", sa.BigInteger(), nullable=False),
    )
    # What can still be counted from before. The use was kept by days of UTC.
    for name, table in (
        ("new:user", "users"), ("new:order", "orders"), ("new:encounter", "encounters"),
    ):
        op.execute(
            f"INSERT INTO daily_tallies SELECT {day}, '{name}', count(*) "
            f"FROM {table} GROUP BY 1"
        )
    op.execute(
        "INSERT INTO daily_tallies SELECT to_char(DATE '1970-01-01' + day, 'YYYY-MM-DD'), "
        "'use:' || kind, sum(count) FROM usage_buckets GROUP BY 1, 2 HAVING sum(count) > 0"
    )
    for name, model, column in (
        ("calls", "model", "calls"), ("input", "model", "input_tokens"),
        ("output", "model", "output_tokens"),
        ("embedding", "embedding_model", "embedding_tokens"),
    ):
        op.execute(
            f"INSERT INTO daily_tallies SELECT {day}, "
            f"'ai:{name}:' || {model}, sum({column}) FROM generation_runs "
            f"WHERE {model} IS NOT NULL GROUP BY 1, 2 HAVING sum({column}) > 0"
        )
    op.execute(
        f"INSERT INTO daily_tallies SELECT {day}, "
        "'ai:error:' || error_code, count(*) FROM generation_runs "
        "WHERE error_code IS NOT NULL GROUP BY 1, 2"
    )


def downgrade():
    op.drop_table("daily_tallies")
