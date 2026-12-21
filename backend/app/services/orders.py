"""Order creation (approved callers only), tracking, cancellation and lifecycle.

Orders are created only by app.services.order_confirmation, which verifies a confirmation ID,
builds a VerifiedOrderApproval and calls create_order_from_approved_cart.
"""
import hmac
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import CommerceSettings
from app.database.session import transaction
from app.models import (Dish, Order, OrderItem, OrderStatus, OrderStatusEvent, Restaurant,
                        User)
from app.schemas.orders import (OrderLine, OrderResponse, OrderRestaurant, StatusEvent)
from app.services.availability import is_accepting_orders
from app.services.cart import cart_fingerprint, cart_rows, lock_user, owned_cart
from app.services.budget import active_budget, require_within
from app.services.catalog import get_user_profile
from app.services.delivery import AddressSnapshot, ApproximateDestination
from app.services.errors import Conflict, NotFound
from app.services.safety import require_safe

NEXT_STATUS = {
    OrderStatus.PLACED: OrderStatus.ACCEPTED,
    OrderStatus.ACCEPTED: OrderStatus.PREPARING,
    OrderStatus.PREPARING: OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.OUT_FOR_DELIVERY: OrderStatus.DELIVERED,
}
CANCELLABLE = frozenset({OrderStatus.PLACED, OrderStatus.ACCEPTED, OrderStatus.PREPARING})


@dataclass(frozen=True)
class VerifiedOrderApproval:
    """Server-side only. Never build this from request or tool arguments."""

    user_id: uuid.UUID
    cart_id: uuid.UUID
    cart_version: int
    cart_fingerprint: str
    delivery_fee: Decimal
    delivery_address: AddressSnapshot | ApproximateDestination
    expires_at: datetime
    confirmation_id: uuid.UUID | None = None


def _delay(status: OrderStatus, settings: CommerceSettings) -> int:
    """Seconds an order stays in `status` before the simulator moves it on."""
    return {
        OrderStatus.PLACED: settings.order_accept_delay_seconds,
        OrderStatus.ACCEPTED: settings.order_prepare_delay_seconds,
        OrderStatus.PREPARING: settings.order_dispatch_delay_seconds,
        OrderStatus.OUT_FOR_DELIVERY: settings.order_delivery_delay_seconds,
    }[status]


def create_order_from_approved_cart(
    session: Session, user: User, approval: VerifiedOrderApproval, *, now: datetime,
    settings: CommerceSettings,
) -> Order:
    """Atomically turn the approved cart into an order.

    Commits the session, including anything the caller already changed in it (for example
    marking a confirmation used); on any failure all of that is rolled back.
    """
    if not isinstance(approval, VerifiedOrderApproval):
        raise TypeError("a VerifiedOrderApproval is required")
    with transaction(session):
        if approval.user_id != user.id:
            raise NotFound("Cart not found")
        lock_user(session, user)
        cart = owned_cart(session, user, approval.cart_id)
        if cart is None:
            raise NotFound("Cart not found")
        if session.scalar(select(Order.id).where(Order.cart_id == cart.id)) is not None:
            raise Conflict("An order already exists for this cart")
        if cart.status != "active":
            raise Conflict("Cart is no longer active")
        if now >= approval.expires_at:
            raise Conflict("Approval has expired")
        fee = approval.delivery_fee
        if not isinstance(fee, Decimal) or not fee.is_finite() or fee < 0 \
                or fee != fee.quantize(Decimal("0.01")):
            raise Conflict("Approved delivery fee is invalid")
        rows = cart_rows(session, cart)
        if not rows:
            raise Conflict("Cart is empty")
        if cart.version != approval.cart_version or not hmac.compare_digest(
                cart_fingerprint(cart, rows), approval.cart_fingerprint):
            raise Conflict("Cart changed after it was approved")
        if any(dish.restaurant_id != cart.restaurant_id for _, dish in rows):
            raise Conflict("Cart items belong to different restaurants")
        restaurant = session.get(Restaurant, cart.restaurant_id, populate_existing=True)
        if restaurant is None or not is_accepting_orders(restaurant, now):
            raise Conflict("Restaurant is not accepting orders right now",
                           code="RESTAURANT_UNAVAILABLE")
        profile = get_user_profile(session, user)
        for _, dish in rows:
            require_safe(dish, profile)

        items = [OrderItem(
            dish_id=dish.id, dish_name_snapshot=dish.name, quantity=item.quantity,
            unit_price=item.unit_price_snapshot,
            line_total=item.unit_price_snapshot * item.quantity) for item, dish in rows]
        subtotal = sum((i.line_total for i in items), Decimal("0"))
        limit, _ = active_budget(cart, profile)
        require_within(limit, current=subtotal + fee, proposed=subtotal + fee)
        order = Order(
            user_id=user.id, cart_id=cart.id, restaurant_id=restaurant.id,
            status=OrderStatus.PLACED, subtotal=subtotal, delivery_fee=fee,
            total=subtotal + fee, delivery_address=asdict(approval.delivery_address),
            created_at=now, status_updated_at=now, confirmation_id=approval.confirmation_id,
            next_status_at=now + timedelta(seconds=_delay(OrderStatus.PLACED, settings)),
            items=items)
        session.add(order)
        cart.status = "checked_out"
        cart.version += 1
        session.flush()
        session.add(OrderStatusEvent(
            order_id=order.id, sequence=1, from_status=None, to_status=OrderStatus.PLACED,
            source="placement", occurred_at=now))
    return order


def _transition(session: Session, order: Order, to: OrderStatus, source: str, *,
                now: datetime, settings: CommerceSettings) -> None:
    """The caller must hold a row lock on the order."""
    last = session.scalar(select(func.max(OrderStatusEvent.sequence))
                          .where(OrderStatusEvent.order_id == order.id))
    session.add(OrderStatusEvent(
        order_id=order.id, sequence=(last or 0) + 1, from_status=order.status, to_status=to,
        source=source, occurred_at=now))
    order.status = to
    order.status_updated_at = now
    order.next_status_at = (now + timedelta(seconds=_delay(to, settings))
                            if to in NEXT_STATUS else None)
    session.flush()


def advance_due_orders(
    session: Session, *, now: datetime, settings: CommerceSettings,
    user_id: uuid.UUID | None = None, order_ids: list[uuid.UUID] | None = None,
    limit: int = 100,
) -> int:
    """Move each due order ONE step. Rows locked by another worker are skipped."""
    query = select(Order).where(
        Order.next_status_at <= now, Order.status.in_(list(NEXT_STATUS)))
    if user_id is not None:
        query = query.where(Order.user_id == user_id)
    if order_ids is not None:
        query = query.where(Order.id.in_(order_ids))
    query = (query.order_by(Order.next_status_at, Order.id).limit(limit)
             .with_for_update(skip_locked=True).execution_options(populate_existing=True))
    with transaction(session):
        orders = list(session.scalars(query))
        for order in orders:
            _transition(session, order, NEXT_STATUS[OrderStatus(order.status)], "simulator",
                        now=now, settings=settings)
    return len(orders)


def _responses(session: Session, orders: list[Order]) -> list[OrderResponse]:
    if not orders:
        return []
    ids = [o.id for o in orders]
    restaurants = {r.id: r for r in session.scalars(select(Restaurant).where(
        Restaurant.id.in_([o.restaurant_id for o in orders])))}
    lines: dict[uuid.UUID, list[OrderLine]] = {i: [] for i in ids}
    for item, dish_source_id in session.execute(
            select(OrderItem, Dish.source_id).outerjoin(Dish, Dish.id == OrderItem.dish_id)
            .where(OrderItem.order_id.in_(ids))
            .order_by(OrderItem.dish_name_snapshot, OrderItem.id)):
        lines[item.order_id].append(OrderLine(
            dish_id=dish_source_id, name=item.dish_name_snapshot, quantity=item.quantity,
            unit_price=item.unit_price, line_total=item.line_total))
    history: dict[uuid.UUID, list[StatusEvent]] = {i: [] for i in ids}
    for event in session.scalars(
            select(OrderStatusEvent).where(OrderStatusEvent.order_id.in_(ids))
            .order_by(OrderStatusEvent.order_id, OrderStatusEvent.sequence)):
        history[event.order_id].append(StatusEvent(
            from_status=event.from_status, to_status=event.to_status, source=event.source,
            occurred_at=event.occurred_at))
    result = []
    for order in orders:
        r = restaurants[order.restaurant_id]
        result.append(OrderResponse(
            order_id=order.id,
            restaurant=OrderRestaurant(id=r.source_id, name=r.name, city=r.city,
                                       cuisine=r.cuisine),
            status=order.status, items=lines[order.id], subtotal=order.subtotal,
            delivery_fee=order.delivery_fee, total=order.total, currency=order.currency,
            created_at=order.created_at, status_updated_at=order.status_updated_at,
            next_status_at=order.next_status_at, can_cancel=order.status in CANCELLABLE,
            destination_source=(order.delivery_address or {}).get("destination_source"),
            is_physical_delivery_address=(order.delivery_address or {}).get(
                "is_physical_delivery_address"),
            history=history[order.id]))
    return result


def _owned_orders(user: User):
    return select(Order).where(Order.user_id == user.id).execution_options(
        populate_existing=True)


def track_order(session: Session, user: User, order_id: uuid.UUID, *, now: datetime,
                settings: CommerceSettings) -> OrderResponse:
    advance_due_orders(session, now=now, settings=settings, user_id=user.id,
                       order_ids=[order_id])
    order = session.scalar(_owned_orders(user).where(Order.id == order_id))
    if order is None:  # Same answer for missing and foreign orders.
        raise NotFound("Order not found")
    return _responses(session, [order])[0]


def list_orders(session: Session, user: User, *, now: datetime, settings: CommerceSettings,
                page: int = 1, page_size: int = 20) -> tuple[list[OrderResponse], int]:
    total = session.scalar(
        select(func.count()).select_from(Order).where(Order.user_id == user.id))
    query = (_owned_orders(user).order_by(Order.created_at.desc(), Order.id)
             .offset((page - 1) * page_size).limit(page_size))
    ids = [o.id for o in session.scalars(query)]
    if ids:
        advance_due_orders(session, now=now, settings=settings, user_id=user.id, order_ids=ids)
    return _responses(session, list(session.scalars(query))), total


def cancel_order(session: Session, user: User, order_id: uuid.UUID, *, now: datetime,
                 settings: CommerceSettings) -> OrderResponse:
    with transaction(session):
        order = session.scalar(
            _owned_orders(user).where(Order.id == order_id).with_for_update())
        if order is None:
            raise NotFound("Order not found")
        if order.status not in CANCELLABLE:
            raise Conflict(f"An order in status {order.status} cannot be cancelled")
        _transition(session, order, OrderStatus.CANCELLED, "customer", now=now,
                    settings=settings)
    return _responses(session, [order])[0]
