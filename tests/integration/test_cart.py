from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal

from commerce_helpers import IST, NOON, add, new_user, use_time, user_of
from sqlalchemy import func, select

from app.database.session import get_session_factory
from app.models import Cart, Dish, User
from app.services import cart as service


def cart(shop, headers):
    return shop.get("/api/cart", headers=headers).json()


def test_cart_lifecycle(shop):
    headers = new_user(shop)
    assert cart(shop, headers)["cart_id"] is None
    first = add(shop, headers).json()
    assert (first["version"], first["restaurant"]["id"], first["subtotal"]) == (
        1, "R001", "99.50")
    again = add(shop, headers, quantity=2).json()
    assert (again["version"], again["items"][0]["quantity"], again["subtotal"]) == (
        2, 3, "298.50")
    url = "/api/cart/items/D0001"
    assert shop.patch(url, headers=headers, json={"quantity": 2}).json()["subtotal"] == "199.00"
    two = add(shop, headers, "D0004").json()
    assert (two["subtotal"], len(two["items"]), two["version"]) == ("349.00", 2, 4)

    assert shop.delete(url, headers=headers).status_code == 204
    assert shop.delete(url, headers=headers).status_code == 404
    assert shop.delete("/api/cart/items/D0004", headers=headers).status_code == 204
    empty = cart(shop, headers)
    assert (empty["restaurant"], empty["items"], empty["version"]) == (None, [], 6)
    switched = add(shop, headers, "D0005").json()  # Restaurant was released.
    assert switched["restaurant"]["id"] == "R002" and switched["cart_id"] == empty["cart_id"]

    assert shop.delete("/api/cart", headers=headers).status_code == 204
    assert shop.delete("/api/cart", headers=headers).status_code == 204
    assert cart(shop, headers)["cart_id"] is None
    assert add(shop, headers).json()["cart_id"] != empty["cart_id"]


def test_rejections_leave_cart_unchanged(shop):
    headers = new_user(shop, budget=20000)  # 99 units must stay within budget.
    for quantity in (0, 100, -1, 1.5, "2"):
        assert add(shop, headers, quantity=quantity).status_code == 422
    assert add(shop, headers, "D9999").status_code == 404
    assert add(shop, headers, "D0006").status_code == 409  # Closed restaurant.
    assert add(shop, headers, "D0008").status_code == 409  # Outside opening hours.
    assert add(shop, headers, quantity=99).status_code == 201
    assert add(shop, headers).status_code == 409  # Would exceed 99.
    assert add(shop, headers, "D0005").status_code == 409  # Other restaurant.
    result = cart(shop, headers)
    assert (result["version"], [i["dish_id"] for i in result["items"]]) == (1, ["D0001"])
    assert shop.patch("/api/cart/items/D0001", headers=headers,
                      json={"quantity": 0}).status_code == 422


def test_profile_conflict_is_rejected(shop):
    headers = new_user(shop, diet="veg", allergens=["peanuts"])
    assert add(shop, headers, "D0003").status_code == 409
    assert add(shop, headers, "D0004").status_code == 409


def test_price_snapshot_is_preserved(shop, session):
    headers = new_user(shop)
    add(shop, headers)
    session.scalar(select(Dish).where(Dish.source_id == "D0001")).price = Decimal("120")
    session.commit()
    line = add(shop, headers).json()["items"][0]
    assert (line["unit_price"], line["current_unit_price"], line["price_changed"],
            line["line_total"]) == ("99.50", "120.00", True, "199.00")


def test_closing_time_blocks_increase_but_not_decrease(shop):
    headers = new_user(shop)
    add(shop, headers, quantity=2)
    use_time(shop, datetime(2026, 12, 22, 23, 30, tzinfo=IST))
    headers_later = headers  # Token expiry uses real time, so it stays valid.
    url = "/api/cart/items/D0001"
    assert shop.patch(url, headers=headers_later, json={"quantity": 3}).status_code == 409
    assert shop.patch(url, headers=headers_later, json={"quantity": 1}).status_code == 200


def test_users_are_isolated(shop):
    first, second = new_user(shop), new_user(shop)
    add(shop, first)
    assert cart(shop, second)["items"] == []
    url = "/api/cart/items/D0001"
    assert shop.patch(url, headers=second, json={"quantity": 5}).status_code == 404
    assert shop.delete(url, headers=second).status_code == 404
    shop.delete("/api/cart", headers=second)
    assert cart(shop, first)["items"][0]["quantity"] == 1


def test_concurrent_adds_create_one_cart(shop, session):
    headers = new_user(shop, budget=5000)  # 8 units must stay within budget.
    user_id = user_of(shop, session, headers).id
    session.rollback()

    def work(_):
        with get_session_factory()() as db:
            service.add_item(db, db.get(User, user_id), "D0001", 1, now=NOON)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, range(8)))
    assert session.scalar(select(func.count()).select_from(Cart)) == 1
    result = cart(shop, headers)
    assert (result["items"][0]["quantity"], result["version"]) == (8, 8)
