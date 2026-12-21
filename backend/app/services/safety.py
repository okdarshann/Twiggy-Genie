"""The single place that decides whether a dish is safe for a profile. Fails closed.

Only structured fields are read (veg_type, jain_friendly, allergens, diet). Names and
descriptions are untrusted dataset text and are deliberately never consulted.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.services.errors import Conflict

KNOWN_ALLERGENS = frozenset(
    {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"})
# Broad terms map to every dataset value they could include: over-excluding is the safe side.
ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut",), "groundnut": ("peanut",), "groundnuts": ("peanut",),
    "tree_nuts": ("tree_nut",), "treenut": ("tree_nut",), "treenuts": ("tree_nut",),
    "nut": ("peanut", "tree_nut"), "nuts": ("peanut", "tree_nut"),
    "eggs": ("egg",), "milk": ("dairy",), "soya": ("soy",), "soybean": ("soy",),
    "soybeans": ("soy",), "soya_bean": ("soy",), "wheat": ("gluten",),
}
VEG_TYPES = ("veg", "egg", "nonveg")
DIET_VEG_TYPES: dict[str, tuple[str, ...]] = {
    "veg": ("veg",), "jain": ("veg",), "eggetarian": ("veg", "egg"), "nonveg": VEG_TYPES,
}

DIETARY = "DIETARY_RESTRICTION_VIOLATION"
ALLERGEN_CONFLICT = "ALLERGEN_CONFLICT"
UNSUPPORTED = "UNSUPPORTED_ALLERGEN"
UNVERIFIED = "UNVERIFIED_ALLERGEN_INFORMATION"


@dataclass(frozen=True)
class AllergenFilter:
    excluded: tuple[str, ...]  # Dataset values that are filtered out.
    unverified: tuple[str, ...]  # Profile values that cannot be checked at all.


@dataclass(frozen=True)
class Violation:
    code: str
    message: str


def normalize_allergen(value: str) -> tuple[str, ...]:
    """Canonical tokens for one value (exact matching only). Never changes stored data."""
    key = "_".join(value.replace("-", " ").replace("_", " ").split()).casefold()
    return ALLERGEN_ALIASES.get(key, (key,)) if key else ()


def allergen_filter(values: Iterable[Any]) -> AllergenFilter:
    excluded: dict[str, None] = {}
    unverified: dict[str, None] = {}
    for value in values:
        names = normalize_allergen(value) if isinstance(value, str) else ()
        if not names or any(name not in KNOWN_ALLERGENS for name in names):
            unverified[str(value)] = None
        excluded.update(dict.fromkeys(n for n in names if n in KNOWN_ALLERGENS))
    return AllergenFilter(tuple(excluded), tuple(unverified))


def _diet_violation(dish: Any, diet: Any) -> Violation | None:
    veg_type = dish.veg_type.strip().casefold() if isinstance(dish.veg_type, str) else None
    if veg_type not in VEG_TYPES:
        return Violation(DIETARY, "Dish has a missing or unknown dietary classification")
    if diet is None:
        return None
    if veg_type not in DIET_VEG_TYPES.get(diet, ()):
        return Violation(DIETARY, "Dish is not allowed by your diet")
    if diet == "jain" and dish.jain_friendly is not True:
        return Violation(DIETARY, "Dish is not marked Jain-friendly")
    return None


def check_dish(dish: Any, profile: Any) -> Violation | None:
    """None means the declared data permits the dish. It is not an allergen-free guarantee."""
    violation = _diet_violation(dish, profile.diet if profile is not None else None)
    if violation is not None or profile is None:
        return violation
    declared = [] if profile.allergens is None else profile.allergens
    if not isinstance(declared, list):
        return Violation(UNSUPPORTED, "Your allergen list is unreadable; please save it again")
    if not declared:
        return None
    user = allergen_filter(declared)
    if user.unverified:
        return Violation(UNSUPPORTED, "These allergens cannot be verified against our data: "
                         + ", ".join(user.unverified))
    if not isinstance(dish.allergens, list):
        return Violation(UNVERIFIED, "Dish allergen information is missing or malformed")
    present: set[str] = set()
    unverifiable = False
    for value in dish.allergens:
        names = normalize_allergen(value) if isinstance(value, str) else ()
        unverifiable |= not names or any(n not in KNOWN_ALLERGENS for n in names)
        present.update(names)
    if present & set(user.excluded):
        return Violation(ALLERGEN_CONFLICT, "Dish lists an allergen from your profile")
    if unverifiable:
        return Violation(UNVERIFIED, "Dish lists an allergen value that cannot be verified")
    return None


def is_dish_compatible(dish: Any, profile: Any) -> bool:
    return check_dish(dish, profile) is None


def require_safe(dish: Any, profile: Any) -> None:
    violation = check_dish(dish, profile)
    if violation is not None:
        raise Conflict(violation.message, code=violation.code,
                       context={"dish_id": dish.source_id})
