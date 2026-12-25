"""Catalogue lookups, search and menus. REST now, MCP tools later.

Profile diet and allergen rules (app.services.safety) are ALWAYS applied; request filters can
only narrow them.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.config import CommerceSettings
from app.models import Dish, Restaurant, User, UserProfile
from app.services.availability import is_accepting_orders
from app.services.delivery import Destination, Estimate, estimate, resolve_destination
from app.services.errors import InvalidRequest, NotFound
from app.services.safety import (DIET_VEG_TYPES, KNOWN_ALLERGENS, VEG_TYPES, AllergenFilter,
                                 allergen_filter, normalize_allergen)  # noqa: F401 (re-export)

ALLERGEN_NOTICE = ("Allergen data is as declared by the dataset. An empty list means none were "
                   "declared; it does not certify the food is free of allergens or "
                   "cross-contamination.")


@dataclass(frozen=True)
class DishFilters:
    veg_only: bool = False
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_spice_level: int | None = None
    max_spice_level: int | None = None
    min_rating: Decimal | None = None


def get_user_profile(session: Session, user: User) -> UserProfile | None:
    return session.scalar(select(UserProfile).where(UserProfile.user_id == user.id)
                          .execution_options(populate_existing=True))


def profile_conditions(profile: UserProfile | None) -> list[ColumnElement[bool]]:
    """SQL form of app.services.safety, never more permissive than it."""
    conditions: list[ColumnElement[bool]] = [Dish.veg_type.in_(VEG_TYPES)]
    if profile is None:
        return conditions
    if profile.diet is not None:
        conditions.append(Dish.veg_type.in_(DIET_VEG_TYPES.get(profile.diet, ())))
        if profile.diet == "jain":
            conditions.append(Dish.jain_friendly.is_(True))
    if profile.allergens:
        # Missing or unrecognised dish metadata is excluded for anyone with an allergy.
        conditions.append(Dish.allergens.contained_by(sorted(KNOWN_ALLERGENS)))
        excluded = allergen_filter(profile.allergens).excluded
        if excluded:
            conditions.append(~Dish.allergens.overlap(list(excluded)))
    return conditions


def _request_conditions(filters: DishFilters, dish_rating: bool) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.veg_only:
        conditions.append(Dish.veg_type == "veg")
    if filters.min_price is not None:
        conditions.append(Dish.price >= filters.min_price)
    if filters.max_price is not None:
        conditions.append(Dish.price <= filters.max_price)
    if filters.min_spice_level is not None:
        conditions.append(Dish.spice_level >= filters.min_spice_level)
    if filters.max_spice_level is not None:
        conditions.append(Dish.spice_level <= filters.max_spice_level)
    if dish_rating and filters.min_rating is not None:
        conditions.append(Dish.rating >= filters.min_rating)
    return conditions


def get_restaurant(session: Session, source_id: str) -> Restaurant | None:
    return session.scalar(select(Restaurant).where(Restaurant.source_id == source_id))


def get_dish(session: Session, source_id: str) -> Dish | None:
    return session.scalar(select(Dish).where(Dish.source_id == source_id))


@dataclass(frozen=True)
class RestaurantMatch:
    restaurant: Restaurant
    is_accepting_orders: bool
    estimate: Estimate | None
    best_eta_minutes: int | None


@dataclass(frozen=True)
class SearchResult:
    items: list[RestaurantMatch]
    total: int
    city: str
    destination: Destination
    allergens: AllergenFilter


def search_restaurants(
    session: Session, user: User, *, now: datetime, settings: CommerceSettings,
    city: str | None = None, cuisine: str | None = None, min_rating: Decimal | None = None,
    filters: DishFilters = DishFilters(), max_eta_minutes: int | None = None,
    include_closed: bool = False, destination_lat: float | None = None,
    destination_lng: float | None = None, page: int = 1, page_size: int = 20,
) -> SearchResult:
    """min_rating applies to the restaurant; `filters` applies to its dishes."""
    profile = get_user_profile(session, user)
    city = (city or (profile.city if profile else None) or "").strip()
    aliases = {"bangalore": "Bengaluru", "banglore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi"}
    city = aliases.get(city.lower(), city)
    if not city:
        raise InvalidRequest("city is required because your profile has no city")
    destination = resolve_destination(session, user, city, destination_lat, destination_lng)

    # One grouped row per restaurant with a compatible dish, so joins cannot duplicate.
    matching = (select(Dish.restaurant_id, func.min(Dish.prep_minutes).label("min_prep"))
                .where(*profile_conditions(profile), *_request_conditions(filters, False))
                .group_by(Dish.restaurant_id).subquery())
    query = (select(Restaurant, matching.c.min_prep)
             .join(matching, matching.c.restaurant_id == Restaurant.id)
             .where(func.lower(Restaurant.city) == city.lower())
             .order_by(Restaurant.rating.desc(), Restaurant.name, Restaurant.source_id))
    if cuisine:
        wanted = cuisine.strip().lower()
        column = func.lower(Restaurant.cuisine)
        query = query.where(column.like("%indian") if wanted == "indian" else column == wanted)
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)

    # Opening hours and ETA are computed here, before pagination, from one row per restaurant.
    matches: list[RestaurantMatch] = []
    for restaurant, min_prep in session.execute(query):
        accepting = is_accepting_orders(restaurant, now)
        if not accepting and not include_closed:
            continue
        travel = estimate(float(restaurant.lat), float(restaurant.lng), destination, settings)
        eta = travel.eta_minutes(min_prep) if travel else None
        if max_eta_minutes is not None and (eta is None or eta > max_eta_minutes):
            continue
        matches.append(RestaurantMatch(restaurant, accepting, travel, eta))

    start = (page - 1) * page_size
    return SearchResult(matches[start:start + page_size], len(matches), city, destination,
                        allergen_filter(profile.allergens if profile else []))


@dataclass(frozen=True)
class Menu:
    restaurant: Restaurant
    is_accepting_orders: bool
    estimate: Estimate | None
    destination: Destination
    dishes: list[Dish]
    allergens: AllergenFilter


def get_menu(
    session: Session, user: User, source_id: str, *, now: datetime,
    settings: CommerceSettings, filters: DishFilters = DishFilters(),
    destination_lat: float | None = None, destination_lng: float | None = None,
) -> Menu:
    restaurant = get_restaurant(session, source_id)
    if restaurant is None:
        raise NotFound("Restaurant not found")
    profile = get_user_profile(session, user)
    destination = resolve_destination(
        session, user, restaurant.city, destination_lat, destination_lng)
    dishes = list(session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant.id, *profile_conditions(profile),
                           *_request_conditions(filters, True))
        .order_by(Dish.source_id)))
    travel = estimate(float(restaurant.lat), float(restaurant.lng), destination, settings)
    return Menu(restaurant, is_accepting_orders(restaurant, now), travel, destination, dishes,
                allergen_filter(profile.allergens if profile else []))
