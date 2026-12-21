"""Idempotent catalogue import driven by config/import_mapping.json.

Dataset text is stored as data and never interpreted. JSON is canonical; CSV is
supported as an alternative, never in addition.
"""
import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant

REQUIRED = {
    "restaurants": ("source_id", "name", "city", "cuisine", "description", "lat", "lng",
                    "rating", "open_hours", "is_open", "price_band"),
    "dishes": ("source_id", "restaurant_source_id", "name", "price", "veg_type",
               "jain_friendly", "spice_level", "allergens", "prep_minutes", "rating"),
}
VEG_TYPES = ("veg", "egg", "nonveg")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")
EXPECTED_DISHES_PER_RESTAURANT = 25
EXPECTED_COUNTS = {"restaurants": 120, "dishes": 3000}  # From the brief; only a warning.


class MappingError(Exception):
    pass


@dataclass
class EntityReport:
    read: int = 0
    failed: int = 0
    inserts: int = 0
    updates: int = 0
    unchanged: int = 0
    not_in_source: int = 0


@dataclass
class ImportReport:
    mode: str
    applied: bool = False
    restaurants: EntityReport = field(default_factory=EntityReport)
    dishes: EntityReport = field(default_factory=EntityReport)
    orphan_dishes: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant {value}")


def _loads(raw: str) -> Any:
    return json.loads(raw, parse_constant=_reject_constant)


def _read_file(path: Path, report: ImportReport) -> Any:
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            return _loads(path.read_text(encoding="utf-8-sig"))
        if suffix == ".jsonl":
            rows = []
            for number, line in enumerate(path.read_text(encoding="utf-8-sig").split("\n"), 1):
                if line.strip():
                    try:
                        rows.append(_loads(line))
                    except ValueError:
                        report.errors.append(f"{path.name} line {number}: malformed JSON")
            return rows
        if suffix == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle, strict=True)
                headers = reader.fieldnames or []
                if len(headers) != len(set(headers)):
                    raise MappingError(f"{path.name}: duplicate column names")
                rows = []
                for row in reader:
                    if None in row or None in row.values():
                        report.errors.append(
                            f"{path.name} line {reader.line_num}: column count mismatch")
                    else:
                        rows.append(row)
                return rows
    except (OSError, ValueError, csv.Error, RecursionError) as exc:
        raise MappingError(f"{path.name}: cannot be read ({type(exc).__name__})") from exc
    raise MappingError(f"{path.name}: unsupported file type")


def _records(data: Any, records_path: str) -> list[tuple[Any, Any]]:
    """Resolve e.g. '$', '$.data' or '$.restaurants[].menu' into (record, parent) pairs."""
    current: list[tuple[Any, Any]] = [(data, None)]
    steps = records_path.removeprefix("$").strip(".")
    for index, segment in enumerate(steps.split("[].") if steps else []):
        if index:  # Fan out the previous array and remember the parent record.
            current = [(item, item) for node, _ in current for item in _as_list(node, records_path)]
        next_nodes = []
        for node, parent in current:
            for key in filter(None, segment.removesuffix("[]").split(".")):
                if not isinstance(node, dict) or key not in node:
                    raise MappingError(f"records_path {records_path!r} not found (at {key!r})")
                node = node[key]
            next_nodes.append((node, parent))
        current = next_nodes
    return [(item, parent) for node, parent in current for item in _as_list(node, records_path)]


def _as_list(node: Any, records_path: str) -> list[Any]:
    if not isinstance(node, list):
        raise MappingError(f"records_path {records_path!r} does not point to an array")
    return node


def _lookup(record: dict[str, Any], parent: Any, name: str) -> Any:
    node: Any = record
    if name.startswith("^."):
        node, name = parent, name[2:]
    if isinstance(node, dict) and name in node:  # Literal key, even if it contains dots.
        return node[name]
    for key in name.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _text(value: Any, label: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{label} must be non-empty text of at most {limit} characters")
    return value


def _source_id(value: Any, label: str) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    return _text(value, label, 200)  # Kept exactly as written.


def _price(value: Any) -> Decimal:
    try:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError
        price = Decimal(str(value).strip())
        if not price.is_finite() or not 0 <= price < Decimal("100000000"):
            raise ValueError
        if price != price.quantize(Decimal("0.01")):
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError("price must be a plain non-negative number (max 2 decimals)") from None
    return price.quantize(Decimal("0.01"))


def _decimal(value: Any, label: str, low: int, high: int, places: int, csv_row: bool) -> Decimal:
    allowed = (str,) if csv_row else (int, float)
    try:
        if isinstance(value, bool) or not isinstance(value, allowed):
            raise InvalidOperation
        number = Decimal(str(value))
        # Reject extra precision instead of silently rounding it.
        if not low <= number <= high or number != number.quantize(Decimal(1).scaleb(-places)):
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(f"{label} must be a number from {low} to {high} "
                         f"with at most {places} decimals") from None
    return number


def _integer(value: Any, label: str, low: int, high: int, csv_row: bool) -> int:
    if csv_row and isinstance(value, str) and re.fullmatch(r"\d{1,6}", value):
        value = int(value)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer from {low} to {high}")
    return value


def _boolean(value: Any, label: str, csv_row: bool) -> bool:
    if csv_row and isinstance(value, str):
        value = {"true": True, "false": False}.get(value.lower(), value)
    if type(value) is not bool:
        raise ValueError(f"{label} must be true or false")
    return value


def _allergens(value: Any, csv_row: bool) -> list[str]:
    if csv_row and isinstance(value, str):
        value = value.split(";") if value else []
    # A missing or unknown value must fail: it can never mean "no allergens".
    if not isinstance(value, list) or any(item not in ALLERGENS for item in value):
        raise ValueError(f"allergens must be a list drawn from {', '.join(ALLERGENS)}")
    return value


def _restaurant_columns(get: Any, csv_row: bool) -> dict[str, Any]:
    hours = _text(get("open_hours"), "open_hours", 11)
    clock = r"([01]\d|2[0-3]):[0-5]\d"
    if not re.fullmatch(f"{clock}-{clock}", hours):
        raise ValueError("open_hours must look like HH:MM-HH:MM")
    return {
        "city": _text(get("city"), "city", 100),
        "cuisine": _text(get("cuisine"), "cuisine", 100),
        "description": _text(get("description"), "description", 5000),
        "lat": _decimal(get("lat"), "lat", -90, 90, 6, csv_row),
        "lng": _decimal(get("lng"), "lng", -180, 180, 6, csv_row),
        "rating": _decimal(get("rating"), "rating", 0, 5, 1, csv_row),
        "open_hours": hours,
        "is_open": _boolean(get("is_open"), "is_open", csv_row),
        "price_band": _integer(get("price_band"), "price_band", 1, 4, csv_row),
    }


def _dish_columns(get: Any, csv_row: bool) -> dict[str, Any]:
    veg_type = get("veg_type")
    if veg_type not in VEG_TYPES:
        raise ValueError(f"veg_type must be one of {', '.join(VEG_TYPES)}")
    return {
        "price": _price(get("price")),
        "restaurant_source_id": _source_id(get("restaurant_source_id"), "restaurant reference"),
        "veg_type": veg_type,
        "jain_friendly": _boolean(get("jain_friendly"), "jain_friendly", csv_row),
        "spice_level": _integer(get("spice_level"), "spice_level", 0, 5, csv_row),
        "allergens": _allergens(get("allergens"), csv_row),
        "prep_minutes": _integer(get("prep_minutes"), "prep_minutes", 0, 1440, csv_row),
        "rating": _decimal(get("rating"), "rating", 0, 5, 1, csv_row),
    }


def _extract(source: Path, entity: str, spec: dict[str, Any],
             report: ImportReport) -> dict[str, dict[str, Any]]:
    fields = spec.get("fields") or {}
    missing = [n for n in REQUIRED[entity] if not fields.get(n)]
    if not spec.get("file") or not spec.get("records_path") or missing:
        raise MappingError(f"{entity}: mapping needs file, records_path and fields {missing}")
    path = (source / spec["file"]).resolve()
    if not path.is_relative_to(source.resolve()):
        raise MappingError(f"{entity}: file must be inside the source directory")

    stats: EntityReport = getattr(report, entity)
    errors_before = len(report.errors)
    pairs = _records(_read_file(path, report), spec["records_path"])
    unreadable = len(report.errors) - errors_before
    stats.read, stats.failed = len(pairs) + unreadable, unreadable
    valid: dict[str, dict[str, Any]] = {}
    for number, (record, parent) in enumerate(pairs, 1):
        where = f"{spec['file']} {entity} record {number}"
        try:
            if not isinstance(record, dict):
                raise ValueError("is not an object")
            if "\\u0000" in json.dumps(record):
                raise ValueError("contains a NUL character")
            row = {
                "source_id": _source_id(_lookup(record, parent, fields["source_id"]), "source_id"),
                "name": _text(_lookup(record, parent, fields["name"]), "name", 300),
                "source_data": record,
            }
            columns = _dish_columns if entity == "dishes" else _restaurant_columns
            row |= columns(lambda name: _lookup(record, parent, fields[name]),
                           path.suffix.lower() == ".csv")
            if row["source_id"] in valid:
                raise ValueError(f"duplicate source_id {row['source_id']!r}")
            valid[row["source_id"]] = row
        except ValueError as exc:
            stats.failed += 1
            report.errors.append(f"{where}: {exc}")
    return valid


def _upsert(session: Session, model: type[Restaurant] | type[Dish],
            rows: dict[str, dict[str, Any]], stats: EntityReport, write: bool) -> dict[str, Any]:
    existing = {r.source_id: r for r in session.scalars(select(model))}
    stats.not_in_source = len(existing.keys() - rows.keys())  # Reported, never deleted.
    result = dict(existing)
    for source_id, values in rows.items():
        current = existing.get(source_id)
        if current is None:
            stats.inserts += 1
            result[source_id] = model(**values)
            if write:
                session.add(result[source_id])
        elif any(getattr(current, k) != v for k, v in values.items()):
            stats.updates += 1
            if write:
                for key, value in values.items():
                    setattr(current, key, value)
        else:
            stats.unchanged += 1
    return result


def run_import(session: Session, source: Path, mapping: dict[str, Any],
               apply: bool = False) -> ImportReport:
    """All-or-nothing: any validation error means nothing is written."""
    report = ImportReport(mode="apply" if apply else "dry-run")
    restaurants = _extract(source, "restaurants", mapping.get("restaurants") or {}, report)
    dishes = _extract(source, "dishes", mapping.get("dishes") or {}, report)
    for source_id, row in list(dishes.items()):
        if row["restaurant_source_id"] not in restaurants:
            report.orphan_dishes += 1
            report.dishes.failed += 1
            report.errors.append(f"dish {source_id!r}: unknown restaurant "
                                 f"{row['restaurant_source_id']!r}")
            del dishes[source_id]
    for entity, expected in EXPECTED_COUNTS.items():
        read = getattr(report, entity).read
        if read != expected:
            report.warnings.append(f"{entity}: read {read}, brief mentions {expected}")

    per_restaurant = Counter(row["restaurant_source_id"] for row in dishes.values())
    uneven = sum(per_restaurant[r] != EXPECTED_DISHES_PER_RESTAURANT for r in restaurants)
    if uneven:
        report.warnings.append(f"{uneven} restaurant(s) do not have "
                               f"{EXPECTED_DISHES_PER_RESTAURANT} dishes")

    write = apply and not report.errors
    with session.begin():
        if write:  # Serialise concurrent imports.
            session.execute(text("SELECT pg_advisory_xact_lock(740001)"))
        with session.no_autoflush:
            stored = _upsert(session, Restaurant, restaurants, report.restaurants, write)
        if write:
            session.flush()
        for row in dishes.values():
            parent = stored[row.pop("restaurant_source_id")]
            # A new restaurant has no ID during a dry run; its dishes are new too.
            row["restaurant_id"] = parent.id
        with session.no_autoflush:
            _upsert(session, Dish, dishes, report.dishes, write)
    report.applied = write
    return report
