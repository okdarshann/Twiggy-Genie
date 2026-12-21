"""Order lifecycle: scheduling fields, delivery address snapshot and status history.

Additive. Existing orders are backfilled: unfinished ones become due immediately, and each
gets one history row for the state it is already in.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column(
        "status_updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
        nullable=False))
    op.add_column("orders", sa.Column("next_status_at", sa.DateTime(timezone=True)))
    op.add_column("orders", sa.Column("delivery_address", postgresql.JSONB()))
    op.execute("UPDATE orders SET status_updated_at = created_at")
    op.execute("UPDATE orders SET next_status_at = now() "
               "WHERE status NOT IN ('DELIVERED', 'CANCELLED')")
    op.create_check_constraint(
        op.f("ck_orders_terminal_not_scheduled"), "orders",
        "status NOT IN ('DELIVERED', 'CANCELLED') OR next_status_at IS NULL")
    op.create_index("ix_orders_next_status_at", "orders", ["next_status_at"],
                    postgresql_where=sa.text("next_status_at IS NOT NULL"))
    op.create_table(
        "order_status_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.SmallInteger(), nullable=False),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
                  nullable=False),
        sa.CheckConstraint("sequence >= 1",
                           name=op.f("ck_order_status_events_sequence_positive")),
        sa.CheckConstraint("source IN ('placement', 'simulator', 'customer', 'migration')",
                           name=op.f("ck_order_status_events_source")),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], ondelete="CASCADE",
            name=op.f("fk_order_status_events_order_id_orders")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_status_events")),
        sa.UniqueConstraint("order_id", "sequence",
                            name=op.f("uq_order_status_events_order_id_sequence")),
        sa.UniqueConstraint("order_id", "to_status",
                            name=op.f("uq_order_status_events_order_id_to_status")),
    )
    op.execute(
        "INSERT INTO order_status_events "
        "(id, order_id, sequence, from_status, to_status, source, occurred_at) "
        "SELECT gen_random_uuid(), id, 1, NULL, status, 'migration', created_at FROM orders")


def downgrade() -> None:
    """Drops history, scheduling and address snapshots. Orders themselves are kept."""
    op.drop_table("order_status_events")
    op.drop_index("ix_orders_next_status_at", table_name="orders")
    op.drop_constraint(op.f("ck_orders_terminal_not_scheduled"), "orders", type_="check")
    for column in ("delivery_address", "next_status_at", "status_updated_at"):
        op.drop_column("orders", column)
