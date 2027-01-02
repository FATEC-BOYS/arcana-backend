"""Each message says which letter dresses it, instead of being recognized by its subject."""

import sqlalchemy as sa
from alembic import op

revision = "0013_mail_letters"
down_revision = "0012_charts_without_drawing"
branch_labels = None
depends_on = None


def upgrade():
    # Messages already waiting keep both empty, and go out as the text they are.
    op.add_column("mail_outbox", sa.Column("letter", sa.String(40), nullable=True))
    op.add_column("mail_outbox", sa.Column("details", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("mail_outbox", "details")
    op.drop_column("mail_outbox", "letter")
