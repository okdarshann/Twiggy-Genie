"""Cart rules. Every query is scoped to the authenticated user.

Each mutation locks the user's row first, so one user's cart writes run one at a time.
"""
import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import transaction
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.schemas.cart import CartLine, CartResponse, CartRestaurant
from app.services.availability import is_accepting_orders
from app.services.catalog import get_dish, get_user_profile, is_dish_compatible
from app.services.errors import Conflict, InvalidRequest, NotFound

MAX_QUANTITY = 99
_RETRYABLE = {"uq_carts_one_active_per_user", "uq_cart_items_cart_id_dish_id"}
T = TypeVar("T")


def lock_user(session: Session, user: User) -> None:
    session.execute(select(User.id).where(User.id == user.id).with_for_update())


def lock_active_cart(session: Session, user: User) -> Cart | None:
    return session.scalar(
        select(Cart).where(Cart.user_id == user.id, Cart.status == "active")
        .with_for_update().execution_options(populate_existing=True))


def cart_rows(session: Session, cart: Cart) -> list[tuple[CartItem, Dish]]:
    query = (select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
             .where(CartItem.cart_id == cart.id)
             .order_by(CartItem.created_at, Dish.source_id)
             .execution_options(populate_existing=True))
    return [(item, dish) for item, dish in session.execute(query)]


def cart_fingerprint(cart: Cart, rows: list[tuple[CartItem, Dish]]) -> str:
    """Digest of what a user approves. Phase 4 stores this at preview time."""
    payload = {
        "cart": str(cart.id),
        "restaurant": str(cart.restaurant_id),
        "items": sorted(
            [dish.source_id, item.quantity, f"{item.unit_price_snapshot:.2f}",
             f"{dish.price:.2f}"]
            for item, dish in rows),
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def _check_quantity(quantity: int) -> None:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise InvalidRequest(f"quantity must be between 1 and {MAX_QUANTITY}")


def _check_orderable(session: Session, user: User, dish: Dish, now: datetime) -> None:
    restaurant = session.get(Restaurant, dish.restaurant_id, populate_existing=True)
    if restaurant is None:
        raise NotFound("Restaurant not found")
    if not is_accepting_orders(restaurant, now):
        raise Conflict("Restaurant is not accepting orders right now")
    if not is_dish_compatible(dish, get_user_profile(session, user)):
        raise Conflict("Dish conflicts with your dietary or allergen profile")


def _mutate(session: Session, operation: Callable[[], T]) -> T:
    for attempt in (1, 2):
        try:
            with transaction(session):
                return operation()
        except IntegrityError as exc:  # Already rolled back by transaction().
            name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if attempt == 2 or name not in _RETRYABLE:
                raise
    raise AssertionError("unreachable")


def _view(session: Session, user: User, cart: Cart | None, now: datetime) -> CartResponse:
    if cart is None:
        return CartResponse(cart_id=None, version=None, restaurant=None, items=[],
                            subtotal=Decimal("0"))
    profile = get_user_profile(session, user)
    lines = [CartLine(
        dish_id=dish.source_id, name=dish.name, quantity=item.quantity,
        unit_price=item.unit_price_snapshot, current_unit_price=dish.price,
        price_changed=item.unit_price_snapshot != dish.price,
        line_total=item.unit_price_snapshot * item.quantity,
        profile_compatible=is_dish_compatible(dish, profile))
        for item, dish in cart_rows(session, cart)]
    restaurant = None
    if cart.restaurant_id is not None:
        r = session.get(Restaurant, cart.restaurant_id, populate_existing=True)
        restaurant = CartRestaurant(id=r.source_id, name=r.name, city=r.city,
                                    is_accepting_orders=is_accepting_orders(r, now))
    return CartResponse(cart_id=cart.id, version=cart.version, restaurant=restaurant,
                        items=lines, subtotal=sum((l.line_total for l in lines), Decimal("0")))


def view_cart(session: Session, user: User, *, now: datetime) -> CartResponse:
    # A shared lock keeps the version and the lines consistent with each other.
    with transaction(session):
        cart = session.scalar(
            select(Cart).where(Cart.user_id == user.id, Cart.status == "active")
            .with_for_update(read=True).execution_options(populate_existing=True))
        return _view(session, user, cart, now)


def add_item(session: Session, user: User, dish_id: str, quantity: int, *,
             now: datetime) -> CartResponse:
    _check_quantity(quantity)

    def operation() -> CartResponse:
        lock_user(session, user)
        dish = get_dish(session, dish_id)
        if dish is None:
            raise NotFound("Dish not found")
        _check_orderable(session, user, dish, now)
        cart = lock_active_cart(session, user)
        if cart is None:
            # A new cart starts at version 1, which counts this first mutation.
            cart = Cart(user_id=user.id, restaurant_id=dish.restaurant_id)
            session.add(cart)
            session.flush()
        else:
            if cart.restaurant_id not in (None, dish.restaurant_id):
                raise Conflict("Your cart has items from another restaurant; clear it first")
            cart.restaurant_id = dish.restaurant_id
            cart.version += 1
        item = session.scalar(select(CartItem).where(
            CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
            .execution_options(populate_existing=True))
        if item is None:
            session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity,
                                 unit_price_snapshot=dish.price))
        elif item.quantity + quantity > MAX_QUANTITY:
            raise Conflict(f"A cart line cannot exceed {MAX_QUANTITY}")
        else:
            item.quantity += quantity
        session.flush()
        return _view(session, user, cart, now)

    return _mutate(session, operation)


def _owned_line(session: Session, user: User, dish_id: str) -> tuple[Cart, CartItem, Dish]:
    cart = lock_active_cart(session, user)
    if cart is not None:
        for item, dish in cart_rows(session, cart):
            if dish.source_id == dish_id:
                return cart, item, dish
    raise NotFound("Item is not in your cart")


def update_item(session: Session, user: User, dish_id: str, quantity: int, *,
                now: datetime) -> CartResponse:
    _check_quantity(quantity)

    def operation() -> CartResponse:
        lock_user(session, user)
        cart, item, dish = _owned_line(session, user, dish_id)
        if quantity > item.quantity:  # Increasing counts as adding.
            _check_orderable(session, user, dish, now)
        item.quantity = quantity
        cart.version += 1
        session.flush()
        return _view(session, user, cart, now)

    return _mutate(session, operation)


def remove_item(session: Session, user: User, dish_id: str) -> None:
    def operation() -> None:
        lock_user(session, user)
        cart, item, _ = _owned_line(session, user, dish_id)
        session.delete(item)
        session.flush()
        if not cart_rows(session, cart):
            cart.restaurant_id = None
        cart.version += 1

    _mutate(session, operation)


def clear_cart(session: Session, user: User) -> None:
    """Idempotent: clearing when there is no active cart does nothing."""
    def operation() -> None:
        lock_user(session, user)
        cart = lock_active_cart(session, user)
        if cart is not None:
            cart.status = "abandoned"
            cart.version += 1

    _mutate(session, operation)


def owned_cart(session: Session, user: User, cart_id: uuid.UUID) -> Cart | None:
    return session.scalar(select(Cart).where(Cart.id == cart_id, Cart.user_id == user.id)
                          .with_for_update().execution_options(populate_existing=True))
