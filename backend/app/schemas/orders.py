import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models import OrderStatus
from app.schemas.catalog import Money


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
    history: list[StatusEvent]


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    page: int
    page_size: int
    total: int
    total_pages: int
