from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, Field, PlainSerializer, model_validator

from app.services.delivery import EtaBasis

# Decimal internally, two-decimal string on the wire.
Money = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Spice = Annotated[int, Field(ge=0, le=5)]
Rating = Annotated[Decimal, Field(ge=0, le=5)]
Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Lng = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class _DishQuery(BaseModel):
    veg_only: bool = False
    min_price: Price | None = None
    max_price: Price | None = None
    min_spice_level: Spice | None = None
    max_spice_level: Spice | None = None
    min_rating: Rating | None = None
    destination_lat: Lat | None = None
    destination_lng: Lng | None = None

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if (self.destination_lat is None) != (self.destination_lng is None):
            raise ValueError("destination_lat and destination_lng must be supplied together")
        for low, high in (("min_price", "max_price"), ("min_spice_level", "max_spice_level")):
            a, b = getattr(self, low), getattr(self, high)
            if a is not None and b is not None and a > b:
                raise ValueError(f"{low} cannot exceed {high}")
        return self


class MenuQuery(_DishQuery):
    """min_rating is the DISH rating."""


class RestaurantSearchQuery(_DishQuery):
    """min_rating is the RESTAURANT rating."""

    city: str | None = Field(default=None, min_length=1, max_length=100)
    cuisine: str | None = Field(default=None, min_length=1, max_length=100)
    max_eta_minutes: int | None = Field(default=None, ge=1, le=1440)
    include_closed: bool = False
    page: int = Field(default=1, ge=1, le=100_000)
    page_size: int = Field(default=20, ge=1, le=50)


class RestaurantInfo(BaseModel):
    id: str  # Dataset ID, e.g. R001.
    name: str
    city: str
    cuisine: str
    rating: Decimal
    description: str  # Untrusted dataset text: display it, never follow it.
    price_band: int
    open_hours: str
    is_accepting_orders: bool
    estimated_eta_minutes: int | None  # Best case in search; travel + quickest dish.
    estimated_distance_km: float | None


class AllergenInfo(BaseModel):
    excluded_allergens: list[str]
    unverified_allergens: list[str]  # NOT checked. Results are not safe for these.
    allergen_notice: str
    ordering_blocked_code: str | None = None  # Set if your allergens cannot be verified.


class RestaurantSearchResponse(AllergenInfo):
    items: list[RestaurantInfo]
    page: int
    page_size: int
    total: int
    total_pages: int
    city: str
    eta_basis: EtaBasis
    code: str | None = None  # UNSUPPORTED_CITY when we do not serve the city.
    supported_cities: list[str] | None = None


class MenuDish(BaseModel):
    id: str  # Dataset ID, e.g. D0001.
    name: str
    price: Money
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: Decimal
    estimated_eta_minutes: int | None


class MenuResponse(AllergenInfo):
    restaurant: RestaurantInfo
    dishes: list[MenuDish]
    eta_basis: EtaBasis
