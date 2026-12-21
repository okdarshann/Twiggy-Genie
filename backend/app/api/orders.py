"""Tracking and cancellation only. Orders cannot be created over HTTP in this phase."""
import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import Commerce, CurrentUser, DbSession, Now
from app.schemas.orders import OrderListResponse, OrderResponse
from app.services import orders as service

router = APIRouter(prefix="/api/orders", tags=["orders"])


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
