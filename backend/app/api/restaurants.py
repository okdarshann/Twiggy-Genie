import math
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import Commerce, CurrentUser, DbSession, Now
from app.models import Restaurant
from app.schemas.catalog import (MenuDish, MenuQuery, MenuResponse, RestaurantInfo,
                                 RestaurantSearchQuery, RestaurantSearchResponse)
from app.services import catalog
from app.services.delivery import SUPPORTED_CITIES, Estimate, is_supported_city

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


def _info(r: Restaurant, accepting: bool, travel: Estimate | None,
          eta: int | None) -> RestaurantInfo:
    return RestaurantInfo(
        id=r.source_id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating,
        description=r.description, price_band=r.price_band, open_hours=r.open_hours,
        is_accepting_orders=accepting, estimated_eta_minutes=eta,
        estimated_distance_km=travel.distance_km if travel else None)


def _allergens(info: catalog.AllergenFilter) -> dict:
    return {"excluded_allergens": list(info.excluded),
            "unverified_allergens": list(info.unverified),
            "allergen_notice": catalog.ALLERGEN_NOTICE,
            "ordering_blocked_code": "UNSUPPORTED_ALLERGEN" if info.unverified else None}


def _filters(query: MenuQuery | RestaurantSearchQuery, dish_rating: bool) -> catalog.DishFilters:
    return catalog.DishFilters(
        veg_only=query.veg_only, min_price=query.min_price, max_price=query.max_price,
        min_spice_level=query.min_spice_level, max_spice_level=query.max_spice_level,
        min_rating=query.min_rating if dish_rating else None)


@router.get("", response_model=RestaurantSearchResponse)
def search(query: Annotated[RestaurantSearchQuery, Query()], user: CurrentUser,
           session: DbSession, now: Now, settings: Commerce):
    result = catalog.search_restaurants(
        session, user, now=now, settings=settings, city=query.city, cuisine=query.cuisine,
        min_rating=query.min_rating, filters=_filters(query, False),
        max_eta_minutes=query.max_eta_minutes, include_closed=query.include_closed,
        destination_lat=query.destination_lat, destination_lng=query.destination_lng,
        page=query.page, page_size=query.page_size)
    return RestaurantSearchResponse(
        items=[_info(m.restaurant, m.is_accepting_orders, m.estimate, m.best_eta_minutes)
               for m in result.items],
        page=query.page, page_size=query.page_size, total=result.total,
        total_pages=math.ceil(result.total / query.page_size), city=result.city,
        eta_basis=result.destination.basis,
        code=None if is_supported_city(result.city) else "UNSUPPORTED_CITY",
        supported_cities=None if is_supported_city(result.city) else list(SUPPORTED_CITIES),
        **_allergens(result.allergens))


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def menu(restaurant_id: str, query: Annotated[MenuQuery, Query()], user: CurrentUser,
         session: DbSession, now: Now, settings: Commerce):
    result = catalog.get_menu(
        session, user, restaurant_id, now=now, settings=settings,
        filters=_filters(query, True), destination_lat=query.destination_lat,
        destination_lng=query.destination_lng)
    travel = result.estimate
    dishes = [MenuDish(
        id=d.source_id, name=d.name, price=d.price, veg_type=d.veg_type,
        jain_friendly=d.jain_friendly, spice_level=d.spice_level, allergens=d.allergens,
        prep_minutes=d.prep_minutes, rating=d.rating,
        estimated_eta_minutes=travel.eta_minutes(d.prep_minutes) if travel else None)
        for d in result.dishes]
    best = min((d.estimated_eta_minutes for d in dishes if d.estimated_eta_minutes is not None),
               default=None)
    return MenuResponse(
        restaurant=_info(result.restaurant, result.is_accepting_orders, travel, best),
        dishes=dishes, eta_basis=result.destination.basis, **_allergens(result.allergens))
