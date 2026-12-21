"""Preview, high-value approval, placement, tracking and cancellation."""
import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query

from app.api.dependencies import Commerce, CurrentUser, DbSession, Now
from app.schemas.orders import (ApprovalRequest, ApprovalResponse, OrderListResponse,
                                OrderResponse, PlaceOrderRequest, PreviewRequest,
                                PreviewResponse)
from app.services import order_confirmation as confirmations
from app.services import orders as service

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=PreviewResponse, status_code=201)
def preview(data: PreviewRequest, user: CurrentUser, session: DbSession, now: Now,
            settings: Commerce):
    return confirmations.preview_order(
        session, user, address_id=data.address_id, now=now, settings=settings)


@router.post("/approve", response_model=ApprovalResponse, status_code=201)
def approve(data: ApprovalRequest, user: CurrentUser, session: DbSession, now: Now,
            settings: Commerce,
            x_approval_key: Annotated[str | None, Header()] = None):
    return confirmations.record_high_value_approval(
        session, user, data.confirmation_id, data.approved_total,
        explicit_approval=data.explicit_approval, approval_key=x_approval_key, now=now,
        settings=settings)


@router.post("/place", response_model=OrderResponse, status_code=201)
def place(data: PlaceOrderRequest, user: CurrentUser, session: DbSession, now: Now,
          settings: Commerce):
    order = confirmations.place_order(
        session, user, data.confirmation_id, now=now, settings=settings)
    return service.track_order(session, user, order.id, now=now, settings=settings)


@router.get("", response_model=OrderListResponse)
def list_orders(user: CurrentUser, session: DbSession, now: Now, settings: Commerce,
                page: Annotated[int, Query(ge=1, le=100_000)] = 1,
                page_size: Annotated[int, Query(ge=1, le=50)] = 20):
    items, total = service.list_orders(
        session, user, now=now, settings=settings, page=page, page_size=page_size)
    return OrderListResponse(items=items, page=page, page_size=page_size, total=total,
                             total_pages=math.ceil(total / page_size))


@router.get("/{order_id}", response_model=OrderResponse)
def track(order_id: uuid.UUID, user: CurrentUser, session: DbSession, now: Now,
          settings: Commerce):
    return service.track_order(session, user, order_id, now=now, settings=settings)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel(order_id: uuid.UUID, user: CurrentUser, session: DbSession, now: Now,
           settings: Commerce):
    return service.cancel_order(session, user, order_id, now=now, settings=settings)
