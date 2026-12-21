import uuid
from datetime import datetime

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.models import OrderStatus
from app.schemas.catalog import Money
from app.schemas.profile import Budget

ConfirmationId = Field(min_length=20, max_length=200)


class OrderRestaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str


class OrderLine(BaseModel):
    dish_id: str | None  # Null if the dish was later deleted; the snapshot remains.
    name: str
    quantity: int
    unit_price: Money
    line_total: Money


class StatusEvent(BaseModel):
    from_status: OrderStatus | None
    to_status: OrderStatus
    source: str
    occurred_at: datetime


class OrderResponse(BaseModel):
    order_id: uuid.UUID
    restaurant: OrderRestaurant
    status: OrderStatus
    items: list[OrderLine]
    subtotal: Money
    delivery_fee: Money
    total: Money
    currency: str
    created_at: datetime
    status_updated_at: datetime
    next_status_at: datetime | None
    can_cancel: bool
    destination_source: str | None = None
    is_physical_delivery_address: bool | None = None
    history: list[StatusEvent]


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    page: int
    page_size: int
    total: int
    total_pages: int


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address_id: uuid.UUID | None = None  # Defaults to your default saved address.


class PreviewResponse(BaseModel):
    confirmation_id: str  # Returned once; only its hash is stored.
    expires_at: datetime
    expires_in_seconds: int
    high_value_approval_required: bool
    preview: dict[str, Any]
    summary: str


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = ConfirmationId
    approved_total: Budget
    explicit_approval: StrictBool  # Must be true; checked by the service.


class ApprovalResponse(BaseModel):
    approved_total: Money
    approved_at: datetime
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = ConfirmationId
