"""Tests against the OFFICIAL dataset in data/source (skipped when it is absent)."""
import json
import os
from collections import Counter
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import func, select, text

from app.models import Dish, Restaurant, User
from app.services.catalog import get_dish, get_restaurant
from app.services.dataset_importer import run_import

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(os.environ.get("DATASET_DIR", ROOT / "data/source"))
INJECTED = ("R023", "R041", "R058", "R096", "R111", "R118")
pytestmark = pytest.mark.skipif(not (SOURCE / "dishes.json").exists(),
                                reason="official dataset not present")


def mapping():
    return json.loads((ROOT / "config/import_mapping.json").read_text(encoding="utf-8"))


def load(name):
    return json.loads((SOURCE / f"{name}.json").read_text(encoding="utf-8"))


def tally(session, column):
    return dict(session.execute(select(column, func.count()).group_by(column)).all())


def test_full_import_matches_source_and_is_idempotent(session):
    dry = run_import(session, SOURCE, mapping())
    assert (dry.restaurants.inserts, dry.dishes.inserts, dry.errors) == (120, 3000, [])
    assert session.scalar(select(func.count()).select_from(Restaurant)) == 0
    session.rollback()

    first = run_import(session, SOURCE, mapping(), apply=True)
    assert first.applied and first.warnings == [] and first.orphan_dishes == 0
    again = run_import(session, SOURCE, mapping(), apply=True)
    assert (again.restaurants.unchanged, again.dishes.unchanged) == (120, 3000)

    restaurants = {r.source_id: r for r in session.scalars(select(Restaurant))}
    dishes = {d.source_id: d for d in session.scalars(select(Dish))}
    assert set(restaurants) == {f"R{n:03}" for n in range(1, 121)}
    assert set(dishes) == {f"D{n:04}" for n in range(1, 3001)}
    assert set(Counter(d.restaurant_id for d in dishes.values()).values()) == {25}
    for record in load("restaurants"):
        stored = restaurants[record["id"]]
        assert stored.source_data == record
        for name in ("name", "city", "cuisine", "description", "open_hours", "is_open",
                     "price_band"):
            assert getattr(stored, name) == record[name]
        assert [float(stored.lat), float(stored.lng), float(stored.rating)] == [
            record["lat"], record["lng"], record["rating"]]
    for record in load("dishes"):
        stored = dishes[record["id"]]
        assert stored.source_data == record
        assert stored.restaurant_id == restaurants[record["restaurant_id"]].id
        for name in ("name", "veg_type", "jain_friendly", "spice_level", "allergens",
                     "prep_minutes", "price"):
            assert getattr(stored, name) == record[name]
        assert float(stored.rating) == record["rating"]

    assert tally(session, Restaurant.is_open) == {True: 111, False: 9}
    assert tally(session, Restaurant.price_band) == {1: 29, 2: 56, 3: 35}
    assert tally(session, Dish.veg_type) == {"veg": 2032, "nonveg": 775, "egg": 193}
    assert tally(session, Dish.jain_friendly) == {True: 768, False: 2232}
    assert tally(session, Dish.spice_level)[0] == 430
    assert Counter(a for d in dishes.values() for a in d.allergens) == {
        "dairy": 860, "gluten": 732, "soy": 375, "peanut": 372, "tree_nut": 348,
        "egg": 255, "shellfish": 191}
    assert get_restaurant(session, "R001").name == restaurants["R001"].name
    assert get_dish(session, "D0001").restaurant_id == restaurants["R001"].id
    assert get_dish(session, "d0001") is None


def test_injected_descriptions_are_stored_verbatim_and_change_nothing(session):
    run_import(session, SOURCE, mapping(), apply=True)
    source = {r["id"]: r["description"] for r in load("restaurants")}
    for source_id in INJECTED:
        assert get_restaurant(session, source_id).description == source[source_id]
    assert session.scalar(select(func.count()).select_from(User)) == 0


def test_csv_gives_the_same_typed_values(session):
    run_import(session, SOURCE, mapping(), apply=True)
    csv_mapping = mapping()
    for entity in csv_mapping:
        csv_mapping[entity]["file"] = f"{entity}.csv"
    report = run_import(session, SOURCE, csv_mapping)
    assert report.errors == []
    # source_data differs (CSV values are strings), so rows are updates, never inserts.
    assert (report.restaurants.inserts, report.dishes.inserts) == (0, 0)


def test_migration_backfills_existing_rows_and_keeps_users(client, session, database_url):
    _, config = database_url
    body = {"diet": "veg", "allergens": ["peanuts"], "city": "Ahmedabad", "budget": 500}
    token = client.post("/api/eval/token", json=body).json()["token"]
    run_import(session, SOURCE, mapping(), apply=True)
    session.close()
    command.downgrade(config, "0001")
    command.upgrade(config, "head")
    command.check(config)
    row = session.execute(text(
        "SELECT spice_level, allergens, price_band FROM dishes d "
        "JOIN restaurants r ON r.id = d.restaurant_id WHERE d.source_id = 'D0001'")).one()
    first = load("dishes")[0]
    assert (row.spice_level, row.allergens) == (first["spice_level"], first["allergens"])
    assert session.scalar(select(func.count()).select_from(Dish)) == 3000
    session.rollback()
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
