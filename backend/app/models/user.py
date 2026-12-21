import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("account_type IN ('regular', 'evaluation')", name="account_type"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(
            "account_type = 'evaluation' OR (email IS NOT NULL AND password_hash IS NOT NULL)",
            name="regular_has_credentials"),
    )

    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100))
    account_type: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))

    profile: Mapped["UserProfile"] = relationship(back_populates="user", cascade="all, delete-orphan")
    addresses: Mapped[list["UserAddress"]] = relationship(
        cascade="all, delete-orphan", order_by="UserAddress.created_at")


class UserProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'jain', 'eggetarian', 'nonveg')", name="diet"),
        CheckConstraint("default_budget > 0", name="budget_positive"),
        CheckConstraint("currency = 'INR'", name="currency"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    diet: Mapped[str | None] = mapped_column(String(20))
    allergens: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    city: Mapped[str | None] = mapped_column(String(100))
    default_budget: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR")

    user: Mapped[User] = relationship(back_populates="profile")


class UserAddress(IdMixin, TimestampMixin, Base):
    __tablename__ = "user_addresses"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude"),
        Index("uq_user_addresses_one_default", "user_id", unique=True,
              postgresql_where=text("is_default")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(50))
    recipient_name: Mapped[str] = mapped_column(String(100))
    phone_number: Mapped[str] = mapped_column(String(20))
    address_line_1: Mapped[str] = mapped_column(String(200))
    address_line_2: Mapped[str | None] = mapped_column(String(200))
    area: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    postal_code: Mapped[str] = mapped_column(String(12))
    country: Mapped[str] = mapped_column(String(2))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    delivery_instructions: Mapped[str | None] = mapped_column(String(500))
    is_default: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
