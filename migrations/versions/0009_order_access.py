"""Links of an order that expire, and e-mails that the owner of the account confirmed."""

import sqlalchemy as sa
from alembic import op

revision = "0009_order_access"
down_revision = "0008_order_key_hashes"
branch_labels = None
depends_on = None

MONTH = 30 * 86400


def upgrade():
    op.add_column("orders", sa.Column("link_expires", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column(
        "link_turn", sa.Integer(), nullable=False, server_default="1"))
    # Links that were already sent get the whole time from now on.
    op.execute(
        "UPDATE orders SET link_expires = CAST(EXTRACT(EPOCH FROM now()) AS INTEGER) "
        f"+ {MONTH} WHERE status = 'released'"
    )
    op.create_index("ix_orders_email", "orders", ["email"])
    op.add_column("users", sa.Column("email_confirmed_at", sa.Integer(), nullable=True))
    op.add_column("reset_tokens", sa.Column(
        "purpose", sa.String(10), nullable=False, server_default="password"))


def downgrade():
    op.execute("DELETE FROM reset_tokens WHERE purpose <> 'password'")
    op.drop_column("reset_tokens", "purpose")
    op.drop_column("users", "email_confirmed_at")
    op.drop_index("ix_orders_email", "orders")
    op.drop_column("orders", "link_turn")
    op.drop_column("orders", "link_expires")
