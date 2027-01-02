"""Each card keeps when its night ends, so that another timezone cannot bring the next one."""

import sqlalchemy as sa
from alembic import op

revision = "0014_night_ends"
down_revision = "0013_mail_letters"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("encounters", sa.Column("ends", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("encounters", "ends")
