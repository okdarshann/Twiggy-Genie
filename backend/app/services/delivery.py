"""ETA = preparation time + travel time over an ESTIMATED road distance.

Straight-line (Haversine) distance times a multiplier. No routing and no live traffic.
"""
import math
import re
import uuid
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.city_centers import CITY_CENTERS
from app.core.config import CommerceSettings
from app.models import Restaurant, User, UserAddress, UserProfile
from app.services.errors import InvalidRequest

EARTH_RADIUS_KM = 6371.0088
SUPPORTED_CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
_PIN = re.compile(r"^[1-9][0-9]{5}$")


class EtaBasis(StrEnum):
    EXPLICIT = "explicit_destination"
    DEFAULT_ADDRESS = "default_address"
    CITY_CENTER = "city_center_approximation"
    UNAVAILABLE = "unavailable"  # No coordinates for this city; no ETA is invented.


@dataclass(frozen=True)
class Destination:
    basis: EtaBasis
    lat: float | None = None
    lng: float | None = None


@dataclass(frozen=True)
class Estimate:
    distance_km: float  # Estimated road distance.
    travel_minutes: int

    def eta_minutes(self, prep_minutes: int) -> int:
        return prep_minutes + self.travel_minutes


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    half_dphi = (phi2 - phi1) / 2
    half_dlambda = math.radians(lng2 - lng1) / 2
    a = math.sin(half_dphi) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(half_dlambda) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def travel_minutes(road_km: float, speed_kmh: float) -> int:
    # Rounding first stops floating-point noise from adding a whole minute.
    return math.ceil(round(road_km / speed_kmh * 60, 6))


def estimate(origin_lat: float, origin_lng: float, destination: Destination,
             settings: CommerceSettings) -> Estimate | None:
    if destination.lat is None or destination.lng is None:
        return None
    road_km = (haversine_km(origin_lat, origin_lng, destination.lat, destination.lng)
               * settings.delivery_road_distance_multiplier)
    return Estimate(round(road_km, 2), travel_minutes(road_km, settings.delivery_average_speed_kmh))


def resolve_destination(session: Session, user: User, city: str,
                        lat: float | None = None, lng: float | None = None) -> Destination:
    """Priority: explicit pair, default address in the same city, city centre."""
    if (lat is None) != (lng is None):
        raise InvalidRequest("destination_lat and destination_lng must be supplied together")
    if lat is not None and lng is not None:
        return Destination(EtaBasis.EXPLICIT, lat, lng)
    address = session.scalar(select(UserAddress).where(
        UserAddress.user_id == user.id, UserAddress.is_default))
    if (address is not None and address.latitude is not None and address.longitude is not None
            and address.city.strip().casefold() == city.strip().casefold()):
        return Destination(EtaBasis.DEFAULT_ADDRESS,
                           float(address.latitude), float(address.longitude))
    center = CITY_CENTERS.get(city.strip().casefold())
    if center is None:
        return Destination(EtaBasis.UNAVAILABLE)
    return Destination(EtaBasis.CITY_CENTER, *center)


@dataclass(frozen=True)
class AddressSnapshot:
    recipient_name: str
    phone_number: str
    address_line_1: str
    city: str
    state: str
    postal_code: str
    country: str = "IN"
    address_line_2: str | None = None
    area: str | None = None
    latitude: str | None = None
    longitude: str | None = None
    delivery_instructions: str | None = None
    destination_source: str = "saved_address"
    is_physical_delivery_address: bool = True


@dataclass(frozen=True)
class ApproximateDestination:
    """Evaluation-only simulation target. It is NOT somewhere a courier could deliver."""

    city: str
    latitude: str
    longitude: str
    destination_source: str = EtaBasis.CITY_CENTER.value
    is_physical_delivery_address: bool = False


def is_supported_city(city: str) -> bool:
    return city.strip().casefold() in CITY_CENTERS


def require_supported_city(city: str) -> None:
    if not is_supported_city(city):
        raise InvalidRequest("Delivery is not supported in this city", code="UNSUPPORTED_CITY",
                             context={"supported_cities": list(SUPPORTED_CITIES)})


def _bad_address(detail: str) -> InvalidRequest:
    return InvalidRequest(detail, code="INVALID_DELIVERY_ADDRESS")


def city_center_destination(city: str) -> Destination:
    """Only for supported cities; call require_supported_city first."""
    return Destination(EtaBasis.CITY_CENTER, *CITY_CENTERS[city.strip().casefold()])


def resolve_order_destination(
    session: Session, user: User, restaurant: Restaurant, settings: CommerceSettings,
    address_id: uuid.UUID | None = None,
) -> AddressSnapshot | ApproximateDestination:
    """Where an order goes. Never substitutes another city and never invents an address."""
    require_supported_city(restaurant.city)
    wanted = restaurant.city.strip().casefold()
    query = select(UserAddress).where(UserAddress.user_id == user.id)
    query = query.where(UserAddress.id == address_id if address_id else UserAddress.is_default)
    address = session.scalar(
        query.with_for_update(read=True).execution_options(populate_existing=True))
    if address is not None:
        require_supported_city(address.city)
        if address.city.strip().casefold() != wanted:
            raise _bad_address("Your delivery address is not in the restaurant's city")
        required = (address.recipient_name, address.phone_number, address.address_line_1,
                    address.state, address.postal_code)
        if (not all(v and v.strip() for v in required) or address.country != "IN"
                or not _PIN.match(address.postal_code.strip())):
            raise _bad_address("Your delivery address is incomplete or invalid")
        return AddressSnapshot(
            recipient_name=address.recipient_name, phone_number=address.phone_number,
            address_line_1=address.address_line_1, address_line_2=address.address_line_2,
            area=address.area, city=address.city, state=address.state,
            postal_code=address.postal_code, country=address.country,
            latitude=None if address.latitude is None else f"{address.latitude:.6f}",
            longitude=None if address.longitude is None else f"{address.longitude:.6f}",
            delivery_instructions=address.delivery_instructions)
    if address_id or user.account_type != "evaluation" \
            or not settings.approximate_evaluation_delivery_enabled:
        raise _bad_address("A saved delivery address is required")
    profile_city = session.scalar(
        select(UserProfile.city).where(UserProfile.user_id == user.id))
    if not profile_city:
        raise _bad_address("Set a city in your profile or save a delivery address")
    require_supported_city(profile_city)
    if profile_city.strip().casefold() != wanted:
        raise _bad_address("The restaurant is not in your profile city")
    lat, lng = CITY_CENTERS[wanted]
    return ApproximateDestination(city=restaurant.city, latitude=f"{lat:.6f}",
                                  longitude=f"{lng:.6f}")
