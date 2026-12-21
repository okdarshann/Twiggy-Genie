"""SYNTHETIC fixtures with made-up field names; not the competition schema."""
import json
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.cli.import_dataset import main
from app.models import Dish, Restaurant
from app.services.dataset_importer import MappingError, run_import

from app.services.dataset_importer import REQUIRED

R_EXTRA = {n: n for n in REQUIRED["restaurants"][2:]}
D_EXTRA = {n: n for n in REQUIRED["dishes"][4:]}
MAPPING = {
    "restaurants": {"file": "r.json", "records_path": "$.data",
                    "fields": {"source_id": "rid", "name": "title"} | R_EXTRA},
    "dishes": {"file": "d.csv", "records_path": "$",
               "fields": {"source_id": "did", "restaurant_source_id": "rid",
                          "name": "title", "price": "cost"} | D_EXTRA},
}
R_VALUES = dict(city="C", cuisine="C", description="x", lat=1.5, lng=2.5, rating=4.5,
                open_hours="18:00-02:00", is_open=False, price_band=3)
RESTAURANTS = [{"rid": "007", "title": "A", "extra": {"k": 1}, **R_VALUES},
               {"rid": 8, "title": "B", **R_VALUES}]
D_HEADER = "veg_type,jain_friendly,spice_level,allergens,prep_minutes,rating"
D_TAIL = "veg,True,0,dairy;gluten,10,4.0"


def csv_text(*rows):
    lines = [f"did,rid,title,cost,{D_HEADER}"]
    lines += [row if row == "short" else f"{row},{D_TAIL}" for row in rows]
    return "\n".join(lines) + "\n"


def write(tmp_path, dishes=csv_text("d1,007,Soup,99.50", "d2,8,Rice,120"),
          restaurants=RESTAURANTS):
    (tmp_path / "r.json").write_text(json.dumps({"data": restaurants}), encoding="utf-8")
    (tmp_path / "d.csv").write_text(dishes, encoding="utf-8")
    return tmp_path


def count(session, model):
    value = session.scalar(select(func.count()).select_from(model))
    session.rollback()
    return value


def test_dry_run_reports_counts_without_writing(tmp_path, session):
    report = run_import(session, write(tmp_path), MAPPING)
    assert (report.restaurants.read, report.restaurants.inserts) == (2, 2)
    assert (report.dishes.read, report.dishes.inserts, report.applied) == (2, 2, False)
    assert len(report.warnings) == 3
    assert count(session, Restaurant) == 0 and count(session, Dish) == 0


def test_mapping_relationships_and_idempotency(tmp_path, session):
    source = write(tmp_path)
    run_import(session, source, MAPPING, apply=True)
    again = run_import(session, source, MAPPING, apply=True)
    assert (again.restaurants.unchanged, again.dishes.unchanged) == (2, 2)
    assert again.dishes.inserts == again.dishes.updates == 0
    write(tmp_path, csv_text("d1,007,Soup,101", "d2,8,Rice,120"))
    assert run_import(session, source, MAPPING, apply=True).dishes.updates == 1
    dish = session.scalar(select(Dish).where(Dish.source_id == "d1"))
    assert dish.price == Decimal("101.00") and dish.name == "Soup"
    assert dish.restaurant.source_id == "007"
    assert dish.restaurant.source_data["extra"] == {"k": 1}
    session.rollback()
    assert count(session, Restaurant) == 2 and count(session, Dish) == 2


def test_invalid_records_block_the_whole_import(tmp_path, session):
    dishes = csv_text("d1,007,Soup,99", "d1,007,Again,1", "d2,404,Orphan,1",
                      "d3,8,Bad,free", "short")
    report = run_import(session, write(tmp_path, dishes), MAPPING, apply=True)
    errors = " ".join(report.errors)
    assert all(s in errors for s in ("duplicate source_id", "unknown restaurant",
                                     "price must", "column count"))
    assert (report.dishes.read, report.dishes.failed, report.orphan_dishes) == (5, 4, 1)
    assert not report.applied and count(session, Restaurant) == 0


def test_database_failure_rolls_back_everything(tmp_path, session):
    session.execute(text("ALTER TABLE dishes ADD CONSTRAINT tmp CHECK (name <> 'Rice')"))
    session.commit()
    try:
        with pytest.raises(IntegrityError):
            run_import(session, write(tmp_path), MAPPING, apply=True)
        session.rollback()
        assert count(session, Restaurant) == 0 and count(session, Dish) == 0
    finally:
        session.execute(text("ALTER TABLE dishes DROP CONSTRAINT tmp"))
        session.commit()


def test_nested_dishes(tmp_path, session):
    dish = dict(did="x", title="Tea", cost=10, veg_type="veg", jain_friendly=True,
                spice_level=0, allergens=[], prep_minutes=10, rating=4)
    write(tmp_path, restaurants=[{"rid": "1", "title": "A", "menu": [dish], **R_VALUES}])
    mapping = {"restaurants": MAPPING["restaurants"], "dishes": {
        "file": "r.json", "records_path": "$.data[].menu",
        "fields": {"source_id": "did", "restaurant_source_id": "^.rid",
                   "name": "title", "price": "cost"} | D_EXTRA}}
    assert run_import(session, tmp_path, mapping, apply=True).applied
    assert count(session, Dish) == 1


@pytest.mark.parametrize("field, value", [
    ("spice_level", 6), ("spice_level", True), ("allergens", ["peanuts"]), ("allergens", None),
    ("jain_friendly", "true"), ("veg_type", "vegan"), ("rating", 4.25),
])
def test_bad_typed_values_are_rejected(tmp_path, session, field, value):
    dish = dict(did="x", rid="007", title="Tea", cost=10, veg_type="veg", jain_friendly=True,
                spice_level=0, allergens=[], prep_minutes=10, rating=4) | {field: value}
    write(tmp_path)
    (tmp_path / "d.json").write_text(json.dumps([dish]), encoding="utf-8")
    mapping = MAPPING | {"dishes": MAPPING["dishes"] | {"file": "d.json"}}
    report = run_import(session, tmp_path, mapping, apply=True)
    assert field in report.errors[0] and not report.applied


def test_incomplete_mapping_and_cli(tmp_path, session):
    with pytest.raises(MappingError):
        run_import(session, write(tmp_path), {})
    mapping = tmp_path / "map.json"
    mapping.write_text(json.dumps(MAPPING), encoding="utf-8")
    args = ["--source", str(tmp_path), "--mapping", str(mapping),
            "--report", str(tmp_path / "report.json")]
    assert main(args) == 0 and count(session, Dish) == 0
    assert main([*args, "--apply"]) == 0 and count(session, Dish) == 2
