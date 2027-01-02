"""Keep only the hash of each order key, like sessions and reset tokens."""

import hashlib

import sqlalchemy as sa
from alembic import op

revision = "0008_order_key_hashes"
down_revision = "0007_orders"
branch_labels = None
depends_on = None


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def upgrade():
    op.add_column("orders", sa.Column("key_hash", sa.String(64), nullable=True))
    op.add_column("orders", sa.Column("release_key_hash", sa.String(64), nullable=True))
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT number, key, release_key FROM orders")).fetchall()
    for number, key, release_key in rows:
        connection.execute(
            sa.text("UPDATE orders SET key_hash = :kh, release_key_hash = :rh WHERE number = :n"),
            {"kh": _hash(key), "rh": _hash(release_key), "n": number},
        )
    with op.batch_alter_table("orders") as batch:
        batch.alter_column("key_hash", existing_type=sa.String(64), nullable=False)
        batch.alter_column("release_key_hash", existing_type=sa.String(64), nullable=False)
        batch.drop_column("key")
        batch.drop_column("release_key")


def downgrade():
    # The plain keys are gone by design. Without any order there is nothing to lose.
    if op.get_bind().execute(sa.text("SELECT count(*) FROM orders")).scalar():
        raise RuntimeError("order keys were hashed and cannot be restored")
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("key", sa.String(64), nullable=False))
        batch.add_column(sa.Column("release_key", sa.String(64), nullable=False))
        batch.drop_column("key_hash")
        batch.drop_column("release_key_hash")
