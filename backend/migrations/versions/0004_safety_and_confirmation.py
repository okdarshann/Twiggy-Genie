"""Cart budget, confirmation snapshots, high-value approvals and one order per confirmation.

Additive. Any pre-existing confirmation has no snapshot and is therefore unusable.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("carts", sa.Column("budget_limit", sa.Numeric(10, 2)))
    op.add_column("carts", sa.Column("budget_source", sa.String(20)))
    op.create_check_constraint(
        op.f("ck_carts_budget_positive"), "carts", "budget_limit > 0")
    op.create_check_constraint(
        op.f("ck_carts_budget_source"), "carts",
        "budget_source IN ('PROFILE_DEFAULT', 'EXPLICIT_REQUEST')")
    op.create_check_constraint(
        op.f("ck_carts_budget_pair"), "carts",
        "(budget_limit IS NULL) = (budget_source IS NULL)")

    op.add_column("order_confirmations", sa.Column("final_total", sa.Numeric(10, 2)))
    op.add_column("order_confirmations", sa.Column("snapshot", postgresql.JSONB()))
    op.add_column("order_confirmations",
                  sa.Column("invalidated_at", sa.DateTime(timezone=True)))
    op.execute(
        "CREATE FUNCTION forbid_confirmation_rewrite() RETURNS trigger AS $$ BEGIN "
        "RAISE EXCEPTION 'order confirmation snapshots are immutable' "
        "USING ERRCODE = 'integrity_constraint_violation'; END $$ LANGUAGE plpgsql")
    op.execute(
        "CREATE TRIGGER order_confirmations_immutable BEFORE UPDATE OF user_id, cart_id, "
        "confirmation_token_hash, cart_version, cart_fingerprint, final_total, snapshot, "
        "expires_at ON order_confirmations FOR EACH ROW "
        "EXECUTE FUNCTION forbid_confirmation_rewrite()")

    op.add_column("orders", sa.Column("confirmation_id", sa.Uuid()))
    op.create_unique_constraint(
        op.f("uq_orders_confirmation_id"), "orders", ["confirmation_id"])
    op.create_foreign_key(
        op.f("fk_orders_confirmation_id_order_confirmations"), "orders",
        "order_confirmations", ["confirmation_id"], ["id"], ondelete="SET NULL")

    op.create_table(
        "high_value_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("confirmation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cart_fingerprint", sa.String(64), nullable=False),
        sa.Column("approved_total", sa.Numeric(10, 2), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
                  nullable=False),
        sa.ForeignKeyConstraint(
            ["confirmation_id"], ["order_confirmations.id"], ondelete="CASCADE",
            name=op.f("fk_high_value_approvals_confirmation_id_order_confirmations")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE",
            name=op.f("fk_high_value_approvals_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_high_value_approvals")),
        sa.UniqueConstraint("confirmation_id",
                            name=op.f("uq_high_value_approvals_confirmation_id")),
    )
    op.create_index(op.f("ix_high_value_approvals_user_id"), "high_value_approvals",
                    ["user_id"])


def downgrade() -> None:
    """Drops approvals, snapshots and cart budgets. Carts and orders are kept."""
    op.drop_table("high_value_approvals")
    op.drop_constraint(op.f("fk_orders_confirmation_id_order_confirmations"), "orders",
                       type_="foreignkey")
    op.drop_constraint(op.f("uq_orders_confirmation_id"), "orders", type_="unique")
    op.drop_column("orders", "confirmation_id")
    op.execute("DROP TRIGGER order_confirmations_immutable ON order_confirmations")
    op.execute("DROP FUNCTION forbid_confirmation_rewrite()")
    for column in ("invalidated_at", "snapshot", "final_total"):
        op.drop_column("order_confirmations", column)
    for name in ("budget_pair", "budget_source", "budget_positive"):
        op.drop_constraint(op.f(f"ck_carts_{name}"), "carts", type_="check")
    op.drop_column("carts", "budget_source")
    op.drop_column("carts", "budget_limit")
