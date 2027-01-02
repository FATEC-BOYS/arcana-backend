"""Orders of the sky frame, and mail for people without an account."""

import sqlalchemy as sa
from alembic import op

revision = "0007_orders"
down_revision = "0006_encounters"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "orders",
        sa.Column("number", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("id", sa.String(36), nullable=False, unique=True),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("release_key", sa.String(64), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("recipe", sa.JSON(), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("released_at", sa.Integer(), nullable=True),
    )
    # Only recovery mail existed before, so waiting rows keep their subject and half an hour of life.
    op.alter_column("mail_outbox", "user_id", existing_type=sa.String(36), nullable=True)
    op.add_column("mail_outbox", sa.Column(
        "subject", sa.String(200), nullable=False, server_default="Redefinir senha — Arcana"))
    op.add_column("mail_outbox", sa.Column("reply_to", sa.String(254), nullable=True))
    op.add_column("mail_outbox", sa.Column("due", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("mail_outbox", sa.Column("expires", sa.Integer(), nullable=True))
    op.execute("UPDATE mail_outbox SET expires = created_at + 1800")
    op.alter_column("mail_outbox", "expires", existing_type=sa.Integer(), nullable=False)


def downgrade():
    op.execute("DELETE FROM mail_outbox WHERE user_id IS NULL")
    for column in ("expires", "due", "reply_to", "subject"):
        op.drop_column("mail_outbox", column)
    op.alter_column("mail_outbox", "user_id", existing_type=sa.String(36), nullable=False)
    op.drop_table("orders")
