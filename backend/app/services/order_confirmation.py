"""Preview, high-value approval and placement. The only route to creating an order.

Every transaction locks the user row first, so it serialises with that user's cart writes.
Restaurant, dish, profile and address rows are share-locked while they are being verified.
"""
import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import CommerceSettings
from app.database.session import transaction
from app.models import (Cart, CartItem, Dish, HighValueApproval, Order, OrderConfirmation,
                        Restaurant, User, UserProfile)
from app.services import cart as carts
from app.services.availability import is_accepting_orders
from app.services.budget import active_budget, require_within
from app.services.delivery import (AddressSnapshot, ApproximateDestination, Destination,
                                   EtaBasis, city_center_destination, estimate,
                                   resolve_order_destination)
from app.services.errors import Conflict, Forbidden, NotFound, ServiceError
from app.services.orders import VerifiedOrderApproval, create_order_from_approved_cart
from app.services.safety import require_safe

DISCLOSURES = (
    "Allergen data is as declared by the dataset and does not rule out cross-contamination.",
    "The ETA is an estimate without routing or live traffic.",
)
SIMULATION_NOTICE = ("SIMULATION ONLY: the destination is an approximate city centre, "
                     "not a physical delivery address.")
# Failures after which the same confirmation must never work again, even if things revert.
_INVALIDATING = frozenset({
    "ORDER_PREVIEW_STALE", "RESTAURANT_UNAVAILABLE", "DISH_UNAVAILABLE", "BUDGET_EXCEEDED",
    "DIETARY_RESTRICTION_VIOLATION", "ALLERGEN_CONFLICT", "UNSUPPORTED_ALLERGEN",
    "UNVERIFIED_ALLERGEN_INFORMATION", "INVALID_DELIVERY_ADDRESS", "UNSUPPORTED_CITY"})


def _hash(raw_id: str) -> str:
    return hashlib.sha256(raw_id.encode()).hexdigest()


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _stale() -> Conflict:
    return Conflict("The order changed after the preview; please preview it again",
                    code="ORDER_PREVIEW_STALE")


@dataclass(frozen=True)
class _Checked:
    cart: Cart
    rows: list[tuple[CartItem, Dish]]
    restaurant: Restaurant
    destination: AddressSnapshot | ApproximateDestination
    subtotal: Decimal
    total: Decimal
    budget: Decimal | None
    budget_source: str | None


def _active_cart(session: Session, user: User) -> tuple[Cart, list[tuple[CartItem, Dish]]]:
    cart = carts.lock_active_cart(session, user)
    rows = carts.cart_rows(session, cart) if cart else []
    if not rows:
        raise Conflict("Cart is empty", code="CART_EMPTY")
    return cart, rows


def _verify(session: Session, user: User, cart: Cart, rows: list[tuple[CartItem, Dish]],
            address_id: uuid.UUID | None, *, now: datetime,
            settings: CommerceSettings) -> _Checked:
    """Every check that must hold both at preview and at placement."""
    restaurant = session.scalar(
        select(Restaurant).where(Restaurant.id == cart.restaurant_id)
        .with_for_update(read=True).execution_options(populate_existing=True))
    if restaurant is None or not is_accepting_orders(restaurant, now):
        raise Conflict("Restaurant is not accepting orders right now",
                       code="RESTAURANT_UNAVAILABLE")
    session.execute(select(Dish.id).where(Dish.id.in_([d.id for _, d in rows]))
                    .order_by(Dish.id).with_for_update(read=True))
    rows = carts.cart_rows(session, cart)  # Re-read now that the dishes are locked.
    profile = session.scalar(
        select(UserProfile).where(UserProfile.user_id == user.id)
        .with_for_update(read=True).execution_options(populate_existing=True))
    for _, dish in rows:
        # The dataset has no per-dish stock flag; this is the only dish availability signal.
        if dish.restaurant_id != restaurant.id:
            raise Conflict("A dish is no longer available", code="DISH_UNAVAILABLE")
        require_safe(dish, profile)
    destination = resolve_order_destination(session, user, restaurant, settings, address_id)
    subtotal = sum((d.price * i.quantity for i, d in rows), Decimal("0"))
    total = subtotal + settings.delivery_fee_inr
    budget, source = active_budget(cart, profile)
    require_within(budget, current=total, proposed=total)
    return _Checked(cart, rows, restaurant, destination, subtotal, total, budget, source)


def _fingerprint(user: User, checked: _Checked, settings: CommerceSettings) -> str:
    payload = {
        "user": str(user.id), "cart": str(checked.cart.id), "version": checked.cart.version,
        "restaurant": str(checked.restaurant.id),
        "items": sorted([d.source_id, i.quantity, _money(d.price)] for i, d in checked.rows),
        "subtotal": _money(checked.subtotal), "fee": _money(settings.delivery_fee_inr),
        "total": _money(checked.total),
        "budget": None if checked.budget is None else _money(checked.budget),
        "budget_source": checked.budget_source, "destination": asdict(checked.destination),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _summary(s: dict[str, Any], ttl: int) -> str:
    lines = [f"Restaurant: {s['restaurant']['name']}", "Items:"]
    lines += [f"- {i['name']} x {i['quantity']}: ₹{i['line_total']}" for i in s["items"]]
    lines += [f"Subtotal: ₹{s['subtotal']}", f"Delivery fee: ₹{s['delivery_fee']}",
              f"Total: ₹{s['total']}"]
    if s["active_budget"] is not None:
        lines += [f"Budget: ₹{s['active_budget']}",
                  f"Remaining budget: ₹{s['remaining_budget']}"]
    lines.append(f"ETA: about {s['eta_minutes']} minutes")
    if s["high_value_approval_required"]:
        lines.append("This is a high-value order and needs a separate approval.")
    lines += s["disclosures"]
    lines.append(f"Confirmation expires in {ttl} seconds.")
    return "\n".join(lines)


def preview_order(session: Session, user: User, *, address_id: uuid.UUID | None = None,
                  now: datetime, settings: CommerceSettings) -> dict[str, Any]:
    raw_id = secrets.token_urlsafe(32)
    ttl = settings.order_confirmation_ttl_seconds
    expires_at = now + timedelta(seconds=ttl)
    with transaction(session):
        carts.lock_user(session, user)
        cart, rows = _active_cart(session, user)
        # Show and approve today's prices. A failure below rolls this back.
        changes = []
        for item, dish in rows:
            if item.unit_price_snapshot != dish.price:
                changes.append(f"Price changed for {dish.name}: ₹"
                               f"{_money(item.unit_price_snapshot)} to ₹{_money(dish.price)}.")
                item.unit_price_snapshot = dish.price
        if changes:
            cart.version += 1
            session.flush()
        checked = _verify(session, user, cart, rows, address_id, now=now, settings=settings)
        carts.invalidate_confirmations(session, cart.id)  # Only the newest preview counts.

        dest = checked.destination
        physical = dest.is_physical_delivery_address
        if physical and dest.latitude is not None and dest.longitude is not None:
            target = Destination(EtaBasis.DEFAULT_ADDRESS, float(dest.latitude),
                                 float(dest.longitude))
        else:
            target = city_center_destination(dest.city)
        travel = estimate(float(checked.restaurant.lat), float(checked.restaurant.lng),
                          target, settings)
        high_value = checked.total > settings.high_value_order_threshold_inr
        snapshot = {
            "restaurant": {"id": checked.restaurant.source_id, "name": checked.restaurant.name},
            "items": [{"dish_id": d.source_id, "name": d.name, "quantity": i.quantity,
                       "unit_price": _money(d.price), "line_total": _money(d.price * i.quantity)}
                      for i, d in checked.rows],
            "subtotal": _money(checked.subtotal),
            "delivery_fee": _money(settings.delivery_fee_inr), "other_charges": "0.00",
            "total": _money(checked.total), "currency": "INR",
            "delivery_destination": asdict(dest),
            "destination_source": dest.destination_source,
            "is_physical_delivery_address": physical,
            "requested_address_id": None if address_id is None else str(address_id),
            "eta_minutes": travel.eta_minutes(max(d.prep_minutes for _, d in checked.rows)),
            "eta_basis": target.basis.value,
            "active_budget": None if checked.budget is None else _money(checked.budget),
            "budget_source": checked.budget_source,
            "remaining_budget": (None if checked.budget is None
                                 else _money(checked.budget - checked.total)),
            "high_value_approval_required": high_value,
            "disclosures": [*changes, *DISCLOSURES,
                            *([] if physical else [SIMULATION_NOTICE])],
            "created_at": now.isoformat(),
        }
        session.add(OrderConfirmation(
            user_id=user.id, cart_id=cart.id, confirmation_token_hash=_hash(raw_id),
            cart_version=cart.version, cart_fingerprint=_fingerprint(user, checked, settings),
            final_total=checked.total, snapshot=snapshot, created_at=now,
            expires_at=expires_at))
    return {"confirmation_id": raw_id, "expires_at": expires_at, "expires_in_seconds": ttl,
            "high_value_approval_required": high_value, "preview": snapshot,
            "summary": _summary(snapshot, ttl)}


def _usable(session: Session, user: User, raw_id: str, now: datetime) -> OrderConfirmation:
    """Lock and return the caller's live confirmation. Foreign IDs look missing."""
    found = session.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_token_hash == _hash(raw_id),
            OrderConfirmation.user_id == user.id)
        .with_for_update().execution_options(populate_existing=True))
    if found is None:
        raise NotFound("Confirmation not found", code="CONFIRMATION_NOT_FOUND")
    if found.used_at is not None:
        raise Conflict("This confirmation was already used", code="CONFIRMATION_ALREADY_USED")
    if found.invalidated_at is not None or found.snapshot is None:
        raise Conflict("This confirmation is no longer valid; preview the order again",
                       code="CONFIRMATION_INVALIDATED")
    if now >= found.expires_at:
        raise Conflict("This confirmation has expired; preview the order again",
                       code="CONFIRMATION_EXPIRED")
    return found


def record_high_value_approval(
    session: Session, user: User, raw_id: str, approved_total: Decimal, *,
    explicit_approval: bool, approval_key: str | None, now: datetime,
    settings: CommerceSettings,
) -> dict[str, Any]:
    """For the trusted orchestration layer only, after the human clearly said yes.

    The backend cannot prove a human spoke; the key limits who is able to assert it.
    """
    key = settings.trusted_approval_key
    if key is None or approval_key is None or not hmac.compare_digest(
            approval_key.encode(), key.get_secret_value().encode()):
        raise Forbidden("Approval can only be recorded by the trusted application",
                        code="HIGH_VALUE_APPROVAL_INVALID")
    if explicit_approval is not True:
        raise Conflict("Explicit approval is required", code="HIGH_VALUE_APPROVAL_INVALID")
    return _record_reconfirmation(session, user, raw_id, approved_total, now=now,
                                  settings=settings)


def _record_reconfirmation(session: Session, user: User, raw_id: str,
                           approved_total: Decimal, *, now: datetime,
                           settings: CommerceSettings) -> dict[str, Any]:
    """Store trusted approval for a high-value order; the total must match the preview."""
    def invalid(detail: str) -> Conflict:
        return Conflict(detail, code="HIGH_VALUE_APPROVAL_INVALID")

    with transaction(session):
        carts.lock_user(session, user)
        confirmation = _usable(session, user, raw_id, now)
        if confirmation.final_total <= settings.high_value_order_threshold_inr:
            raise invalid("This order does not need high-value approval")
        if approved_total != confirmation.final_total:
            raise invalid("The approved total does not match the previewed total")
        if session.scalar(select(HighValueApproval.id).where(
                HighValueApproval.confirmation_id == confirmation.id)) is not None:
            raise invalid("Approval was already recorded")
        approval = HighValueApproval(
            confirmation_id=confirmation.id, user_id=user.id,
            cart_fingerprint=confirmation.cart_fingerprint, approved_total=approved_total,
            approved_at=now)
        session.add(approval)
        confirmation.high_value_approved_at = now
        expires_at = confirmation.expires_at
    return {"approved_total": approved_total, "approved_at": now, "expires_at": expires_at}


def _check_approval(session: Session, user: User, confirmation: OrderConfirmation,
                    total: Decimal, settings: CommerceSettings) -> None:
    if total <= settings.high_value_order_threshold_inr:
        return
    approval = session.scalar(select(HighValueApproval).where(
        HighValueApproval.confirmation_id == confirmation.id)
        .execution_options(populate_existing=True))
    if approval is None:
        raise Conflict("This order needs a separate high-value approval",
                       code="HIGH_VALUE_APPROVAL_REQUIRED")
    if (approval.user_id != user.id or approval.approved_total != total
            or approval.cart_fingerprint != confirmation.cart_fingerprint
            or approval.approved_at >= confirmation.expires_at):
        raise Conflict("The high-value approval does not match this order",
                       code="HIGH_VALUE_APPROVAL_INVALID")


def place_order(session: Session, user: User, raw_id: str, *, now: datetime,
                settings: CommerceSettings) -> Order:
    """Consume the confirmation and create the order in one transaction."""
    confirmation_id = None
    try:
        with transaction(session):
            carts.lock_user(session, user)
            confirmation = _usable(session, user, raw_id, now)
            confirmation_id = confirmation.id
            cart, rows = _active_cart(session, user)
            if cart.id != confirmation.cart_id or cart.version != confirmation.cart_version \
                    or any(i.unit_price_snapshot != d.price for i, d in rows):
                raise _stale()
            address = confirmation.snapshot["requested_address_id"]
            checked = _verify(session, user, cart, rows,
                              uuid.UUID(address) if address else None, now=now,
                              settings=settings)
            if any(i.unit_price_snapshot != d.price for i, d in checked.rows) or \
                    not hmac.compare_digest(_fingerprint(user, checked, settings),
                                            confirmation.cart_fingerprint):
                raise _stale()
            _check_approval(session, user, confirmation, checked.total, settings)
            confirmation.used_at = now  # Committed together with the order, or not at all.
            order = create_order_from_approved_cart(
                session, user, VerifiedOrderApproval(
                    user_id=user.id, cart_id=cart.id, cart_version=cart.version,
                    cart_fingerprint=carts.cart_fingerprint(cart, checked.rows),
                    delivery_fee=settings.delivery_fee_inr,
                    delivery_address=checked.destination,
                    expires_at=confirmation.expires_at, confirmation_id=confirmation.id),
                now=now, settings=settings)
        return order
    except ServiceError as exc:
        if confirmation_id is not None and exc.code in _INVALIDATING:
            with transaction(session):
                session.execute(update(OrderConfirmation).where(
                    OrderConfirmation.id == confirmation_id,
                    OrderConfirmation.used_at.is_(None)).values(invalidated_at=now))
        raise
