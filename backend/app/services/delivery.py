"""ETA = preparation time + travel time over an ESTIMATED road distance.

Straight-line (Haversine) distance times a multiplier. No routing and no live traffic.
"""
import math
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.city_centers import CITY_CENTERS
from app.core.config import CommerceSettings
from app.models import User, UserAddress
from app.services.errors import InvalidRequest

EARTH_RADIUS_KM = 6371.0088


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
