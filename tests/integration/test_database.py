import uuid
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database.session import check_database
from app.models import Cart, CartItem, Dish, Order, OrderItem, Restaurant, User


def new_user(session) -> User:
    user = User(display_name="t", account_type="evaluation")
    session.add(user)
    session.commit()
    return user


RESTAURANT = dict(city="C", cuisine="C", description="x", lat=0, lng=0, rating=4,
                  open_hours="10:00-23:00", is_open=True, price_band=1, source_data={})
DISH = dict(price=Decimal("10"), veg_type="veg", jain_friendly=False, spice_level=0,
            allergens=[], prep_minutes=10, rating=4, source_data={})


def catalogue(session) -> tuple[Restaurant, Dish]:
    restaurant = Restaurant(source_id="r1", name="R", **RESTAURANT)
    dish = Dish(source_id="d1", name="D", restaurant=restaurant, **DISH)
    session.add(dish)
    session.commit()
    return restaurant, dish


def rejected(session, obj) -> None:
    session.add(obj)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_connection_and_migrated_tables(session):
    check_database(session)
    assert {"users", "user_profiles", "user_addresses", "restaurants", "dishes", "carts",
            "cart_items", "orders", "order_items", "order_confirmations"} <= set(
        inspect(session.connection()).get_table_names())


def test_unique_and_foreign_keys(session):
    catalogue(session)
    rejected(session, Restaurant(source_id="r1", name="again", **RESTAURANT))
    rejected(session, Dish(source_id="d2", restaurant_id=uuid.uuid4(), name="x", **DISH))


def test_one_active_cart_and_positive_quantity(session):
    _, dish = catalogue(session)
    user = new_user(session)
    cart = Cart(user_id=user.id)
    session.add_all([cart, Cart(user_id=user.id, status="abandoned")])
    session.commit()
    cart_id = cart.id
    rejected(session, Cart(user_id=user.id))
    rejected(session, CartItem(cart_id=cart_id, dish_id=dish.id, quantity=0,
                               unit_price_snapshot=1))


def test_cart_and_order_ownership_and_snapshots(session):
    restaurant, dish = catalogue(session)
    owner, other = new_user(session), new_user(session)
    cart = Cart(user_id=owner.id)
    session.add(cart)
    session.commit()
    values = dict(cart_id=cart.id, restaurant_id=restaurant.id, subtotal=10,
                  delivery_fee=0, total=10)
    rejected(session, Cart(user_id=None))
    rejected(session, Order(user_id=other.id, **values))
    order = Order(user_id=owner.id, items=[OrderItem(
        dish_id=dish.id, dish_name_snapshot="D", quantity=1, unit_price=10, line_total=10)],
        **values)
    session.add(order)
    session.commit()
    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE order_items SET dish_name_snapshot = 'changed'"))
    session.rollback()
    session.delete(owner)
    with pytest.raises(IntegrityError):  # History is not cascaded away.
        session.commit()


def test_downgrade_and_upgrade(database_url, session):
    session.close()
    _, config = database_url
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)  # Models and migration agree.


def test_migration_0003_backfills_existing_orders(database_url, session):
    restaurant, _ = catalogue(session)
    user = new_user(session)
    cart = Cart(user_id=user.id, status="checked_out")
    session.add(cart)
    session.commit()
    ids = (str(cart.id), str(user.id), str(restaurant.id))
    session.close()
    _, config = database_url
    command.downgrade(config, "0002")
    session.execute(text(
        "INSERT INTO orders (id, cart_id, user_id, restaurant_id, status, subtotal, "
        "delivery_fee, total, currency) VALUES (gen_random_uuid(), :c, :u, :r, "
        "'PREPARING', 10, 0, 10, 'INR')"), dict(zip("cur", ids)))
    session.commit()
    session.close()
    command.upgrade(config, "head")
    command.check(config)
    row = session.execute(text(
        "SELECT o.next_status_at IS NOT NULL AS due, o.status_updated_at = o.created_at AS same, "
        "e.to_status, e.source FROM orders o JOIN order_status_events e ON e.order_id = o.id"
    )).one()
    assert tuple(row) == (True, True, "PREPARING", "migration")
