import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from commerce_helpers import IST, NOON, SETTINGS, add, at, new_user, use_time, user_of
from sqlalchemy import func, select

from app.database.session import get_session_factory
from app.models import Dish, Order, OrderStatusEvent, Restaurant
from app.services import cart as carts
from app.services.errors import Conflict, NotFound
from app.services.orders import (AddressSnapshot, VerifiedOrderApproval,
                                 advance_due_orders, create_order_from_approved_cart)
from app.simulator.order_simulator import run_once

ADDRESS = AddressSnapshot(recipient_name="P", phone_number="+91 90000 00000",
                          address_line_1="1 Road", city="Pune", state="MH",
                          postal_code="411001")


def prepared(shop, session, quantity=2):
    headers = new_user(shop)
    add(shop, headers, quantity=quantity)
    user = user_of(shop, session, headers)
    cart = carts.lock_active_cart(session, user)
    approval = VerifiedOrderApproval(
        user_id=user.id, cart_id=cart.id, cart_version=cart.version,
        cart_fingerprint=carts.cart_fingerprint(cart, carts.cart_rows(session, cart)),
        delivery_fee=Decimal("30.00"), delivery_address=ADDRESS,
        expires_at=NOON + timedelta(minutes=10))
    session.commit()
    return headers, user, approval


def place(session, user, approval, now=NOON):
    return create_order_from_approved_cart(
        session, user, approval, now=now, settings=SETTINGS)


def step(session, seconds):
    return advance_due_orders(session, now=at(seconds), settings=SETTINGS)


def statuses(shop, headers, order_id):
    body = shop.get(f"/api/orders/{order_id}", headers=headers).json()
    return body["status"], [e["to_status"] for e in body["history"]]


def test_create_and_snapshots(shop, session):
    headers, user, approval = prepared(shop, session)
    order = place(session, user, approval)
    dish = session.scalar(select(Dish).where(Dish.source_id == "D0001"))
    dish.name, dish.price = "Renamed", Decimal("999")
    session.commit()
    body = shop.get(f"/api/orders/{order.id}", headers=headers).json()
    assert (body["subtotal"], body["delivery_fee"], body["total"], body["status"]) == (
        "199.00", "30.00", "229.00", "PLACED")
    assert body["items"] == [{"dish_id": "D0001", "name": "D0001", "quantity": 2,
                              "unit_price": "99.50", "line_total": "199.00"}]
    assert order.delivery_address["postal_code"] == "411001"
    assert shop.get("/api/cart", headers=headers).json()["cart_id"] is None
    assert shop.get("/api/orders", headers=headers).json()["total"] == 1
    with pytest.raises(Conflict, match="already exists"):
        place(session, user, approval)


@pytest.mark.parametrize("change", [
    {"cart_version": 9}, {"cart_fingerprint": "0" * 64}, {"delivery_fee": Decimal("-1")},
    {"delivery_fee": Decimal("1.005")}, {"expires_at": NOON},
])
def test_bad_approval_is_rejected(shop, session, change):
    _, user, approval = prepared(shop, session)
    with pytest.raises(Conflict):
        place(session, user, replace(approval, **change))
    assert session.scalar(select(func.count()).select_from(Order)) == 0


def test_foreign_or_fake_approval_is_rejected(shop, session):
    _, user, approval = prepared(shop, session)
    _, other, _ = prepared(shop, session)
    with pytest.raises(NotFound):
        place(session, other, approval)
    with pytest.raises(NotFound):
        place(session, other, replace(approval, user_id=other.id))
    with pytest.raises(TypeError):
        place(session, user, {"cart_id": approval.cart_id})


def test_changed_closed_or_empty_cart_cannot_be_ordered(shop, session):
    headers, user, approval = prepared(shop, session)
    with pytest.raises(Conflict, match="not accepting"):
        place(session, user, replace(
            approval, expires_at=NOON + timedelta(days=1)),
            now=datetime(2026, 12, 22, 23, 30, tzinfo=IST))
    session.scalar(select(Restaurant).where(Restaurant.source_id == "R001")).is_open = False
    session.commit()
    with pytest.raises(Conflict, match="not accepting"):
        place(session, user, approval)
    shop.delete("/api/cart/items/D0001", headers=headers)
    cart = carts.lock_active_cart(session, user)
    empty = replace(approval, cart_version=cart.version)
    session.commit()
    with pytest.raises(Conflict, match="empty"):
        place(session, user, empty)


def test_no_public_order_creation(shop):
    headers = new_user(shop)
    add(shop, headers)
    assert shop.post("/api/orders", headers=headers, json={}).status_code == 405


def test_full_lifecycle_never_skips(shop, session):
    headers, user, approval = prepared(shop, session)
    order_id = place(session, user, approval).id
    assert step(session, 4) == 0
    # Very overdue orders still move only one state per tick.
    expected = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for index, seconds in enumerate((1000, 2000, 3000, 4000), start=1):
        assert step(session, seconds) == 1
        use_time(shop, at(seconds))
        assert statuses(shop, headers, order_id) == (expected[index], expected[:index + 1])
    assert step(session, 9999) == 0
    assert session.get(Order, order_id).next_status_at is None


def test_tracking_advances_due_orders(shop, session):
    headers, user, approval = prepared(shop, session)
    order_id = place(session, user, approval).id
    assert statuses(shop, headers, order_id)[0] == "PLACED"
    use_time(shop, at(6))
    assert statuses(shop, headers, order_id)[0] == "ACCEPTED"


@pytest.mark.parametrize("ticks, allowed", [(0, True), (1, True), (2, True), (3, False),
                                            (4, False)])
def test_cancellation(shop, session, ticks, allowed):
    headers, user, approval = prepared(shop, session)
    order_id = place(session, user, approval).id
    for tick in range(1, ticks + 1):
        step(session, tick * 100)
    url = f"/api/orders/{order_id}/cancel"
    response = shop.post(url, headers=headers)
    assert response.status_code == (200 if allowed else 409)
    if allowed:
        assert response.json()["status"] == "CANCELLED"
        assert response.json()["history"][-1]["source"] == "customer"
        assert shop.post(url, headers=headers).status_code == 409
        assert step(session, 9999) == 0


def test_orders_are_private(shop, session):
    _, user, approval = prepared(shop, session)
    order_id = place(session, user, approval).id
    stranger = new_user(shop)
    assert shop.get(f"/api/orders/{order_id}", headers=stranger).status_code == 404
    assert shop.post(f"/api/orders/{order_id}/cancel", headers=stranger).status_code == 404
    assert shop.get("/api/orders", headers=stranger).json()["items"] == []
    assert session.get(Order, order_id).status == "PLACED"


def test_locked_orders_are_skipped(shop, session):
    _, user, approval = prepared(shop, session)
    order_id = place(session, user, approval).id
    with get_session_factory()() as holder:
        holder.execute(select(Order).where(Order.id == order_id).with_for_update())
        assert run_once(get_session_factory(), SETTINGS, now=at(100)) == 0
        holder.rollback()
    assert run_once(get_session_factory(), SETTINGS, now=at(100)) == 1


def test_concurrent_workers_do_not_duplicate_transitions(shop, session):
    for _ in range(5):
        _, user, approval = prepared(shop, session)
        place(session, user, approval)
    barrier = threading.Barrier(6)

    def work(_):
        barrier.wait()
        return run_once(get_session_factory(), SETTINGS, now=at(6))

    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(work, range(6))) == 5
    assert session.scalar(select(func.count()).select_from(OrderStatusEvent)) == 10
