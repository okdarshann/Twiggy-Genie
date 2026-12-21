"""SYNTHETIC catalogue and helpers for Phase 3 tests."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.api.dependencies import get_now
from app.core.config import CommerceSettings
from app.models import Dish, Restaurant, User

IST = ZoneInfo("Asia/Kolkata")
NOON = datetime(2026, 12, 22, 12, 0, tzinfo=IST).astimezone(timezone.utc)
SETTINGS = CommerceSettings(_env_file=None)
LAT, LNG = 18.5203, 73.8567  # Pune reference point.


def at(seconds: int) -> datetime:
    return NOON + timedelta(seconds=seconds)


def restaurant(source_id: str, **changes) -> Restaurant:
    values = dict(source_id=source_id, name=source_id, city="Pune", cuisine="Chinese",
                  description="untrusted", lat=Decimal("18.520300"), lng=Decimal("73.856700"),
                  rating=Decimal("4.0"), open_hours="10:00-23:00", is_open=True,
                  price_band=2, source_data={"secret": "raw"}) | changes
    return Restaurant(**values)


def dish(source_id: str, owner: Restaurant, **changes) -> Dish:
    values = dict(source_id=source_id, name=source_id, price=Decimal("100.00"),
                  veg_type="veg", jain_friendly=False, spice_level=1, allergens=[],
                  prep_minutes=10, rating=Decimal("4.0"), source_data={}) | changes
    return Dish(restaurant=owner, **values)


def seed(session) -> None:
    r1 = restaurant("R001", rating=Decimal("4.5"))
    # About 11 km north of the city centre.
    r2 = restaurant("R002", cuisine="Biryani", rating=Decimal("3.5"), lat=Decimal("18.620300"))
    r3 = restaurant("R003", rating=Decimal("5.0"), is_open=False)
    r4 = restaurant("R004", city="Mumbai", lat=Decimal("19.036420"), lng=Decimal("72.859470"))
    r5 = restaurant("R005", open_hours="18:00-02:00")
    session.add_all([
        dish("D0001", r1, price=Decimal("99.50"), jain_friendly=True),
        dish("D0002", r1, veg_type="egg", allergens=["egg"], spice_level=4, prep_minutes=5),
        dish("D0003", r1, veg_type="nonveg", price=Decimal("300.00")),
        dish("D0004", r1, allergens=["peanut", "tree_nut"], price=Decimal("150.00")),
        dish("D0005", r2, price=Decimal("250.00"), spice_level=5, prep_minutes=20),
        dish("D0006", r3), dish("D0007", r4), dish("D0008", r5),
    ])
    session.commit()


def use_time(client, moment: datetime) -> None:
    client.app.dependency_overrides[get_now] = lambda: moment


def new_user(client, *, diet="nonveg", allergens=(), city="Pune", budget=500) -> dict[str, str]:
    body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
    token = client.post("/api/eval/token", json=body).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def user_of(client, session, headers) -> User:
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    return session.scalar(select(User).where(User.id == user_id))


def add(client, headers, dish_id="D0001", quantity=1):
    return client.post("/api/cart/items", headers=headers,
                       json={"dish_id": dish_id, "quantity": quantity})
