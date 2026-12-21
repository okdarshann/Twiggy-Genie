"""Cart and order tables. Behaviour lives in app.services."""
import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
                        Numeric, SmallInteger, String, UniqueConstraint, func, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedMixin, IdMixin, TimestampMixin


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


def _owned_cart(ondelete: str) -> ForeignKeyConstraint:
    """The referenced cart must belong to the same user."""
    return ForeignKeyConstraint(["cart_id", "user_id"], ["carts.id", "carts.user_id"],
                                ondelete=ondelete)


class Cart(IdMixin, TimestampMixin, Base):
    __tablename__ = "carts"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        CheckConstraint("status IN ('active', 'checked_out', 'abandoned')", name="status"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("budget_limit > 0", name="budget_positive"),
        CheckConstraint("budget_source IN ('PROFILE_DEFAULT', 'EXPLICIT_REQUEST')",
                        name="budget_source"),
        CheckConstraint("(budget_limit IS NULL) = (budget_source IS NULL)", name="budget_pair"),
        Index("uq_carts_one_active_per_user", "user_id", unique=True,
              postgresql_where=text("status = 'active'")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    restaurant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    version: Mapped[int] = mapped_column(default=1, server_default=text("1"))
    budget_limit: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    budget_source: Mapped[str | None] = mapped_column(String(20))

    items: Mapped[list["CartItem"]] = relationship(cascade="all, delete-orphan")


class CartItem(IdMixin, TimestampMixin, Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_snapshot >= 0", name="price_non_negative"),
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[int]
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Order(IdMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        _owned_cart("RESTRICT"),
        UniqueConstraint("cart_id"),
        UniqueConstraint("confirmation_id"),
        CheckConstraint("status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', "
                        "'DELIVERED', 'CANCELLED')", name="status"),
        CheckConstraint("subtotal >= 0 AND delivery_fee >= 0", name="amounts_non_negative"),
        CheckConstraint("total = subtotal + delivery_fee", name="total_matches"),
        CheckConstraint("currency = 'INR'", name="currency"),
        Index("ix_orders_user_id_created_at", "user_id", "created_at"),
        CheckConstraint("status NOT IN ('DELIVERED', 'CANCELLED') OR next_status_at IS NULL",
                        name="terminal_not_scheduled"),
        Index("ix_orders_next_status_at", "next_status_at",
              postgresql_where=text("next_status_at IS NOT NULL")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    cart_id: Mapped[uuid.UUID]
    restaurant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=OrderStatus.PLACED)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())
    next_status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Null only for orders created before migration 0003.
    delivery_address: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    confirmation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("order_confirmations.id", ondelete="SET NULL"))

    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan")


class OrderItem(IdMixin, CreatedMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="price_non_negative"),
        CheckConstraint("line_total = unit_price * quantity", name="line_total_matches"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dishes.id", ondelete="SET NULL"))
    dish_name_snapshot: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class OrderStatusEvent(IdMixin, Base):
    """One row per state an order has entered. The lifecycle never revisits a state."""

    __tablename__ = "order_status_events"
    __table_args__ = (
        UniqueConstraint("order_id", "sequence"),
        UniqueConstraint("order_id", "to_status"),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint("source IN ('placement', 'simulator', 'customer', 'migration')",
                        name="source"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    sequence: Mapped[int] = mapped_column(SmallInteger)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())


class OrderConfirmation(IdMixin, CreatedMixin, Base):
    __tablename__ = "order_confirmations"
    __table_args__ = (
        _owned_cart("CASCADE"),
        CheckConstraint("cart_version >= 1", name="version_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_id: Mapped[uuid.UUID] = mapped_column(index=True)
    confirmation_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    cart_version: Mapped[int]
    cart_fingerprint: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    high_value_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    final_total: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # Never updated.
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HighValueApproval(IdMixin, CreatedMixin, Base):
    __tablename__ = "high_value_approvals"
    __table_args__ = (UniqueConstraint("confirmation_id"),)

    confirmation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_confirmations.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_fingerprint: Mapped[str] = mapped_column(String(64))
    approved_total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
