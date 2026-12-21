import uuid
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (AfterValidator, BaseModel, ConfigDict, Field, StringConstraints,
                      model_validator)


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


def text_type(max_length: int, min_length: int = 1) -> type[str]:
    return Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=min_length, max_length=max_length)]


def normalize_allergens(values: list[str]) -> list[str]:
    cleaned = [" ".join(v.split()).casefold() for v in values]
    if any(not v or len(v) > 64 for v in cleaned):
        raise ValueError("each allergen must be 1 to 64 characters")
    return list(dict.fromkeys(cleaned))


Allergens = Annotated[list[str], Field(max_length=50), AfterValidator(normalize_allergens)]
City = text_type(100)
Budget = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diet: Diet | None = None
    allergens: Allergens | None = None
    city: City | None = None
    default_budget: Budget | None = None

    @model_validator(mode="after")
    def reject_nulls(self) -> Self:
        for name in ("diet", "allergens"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


Latitude = Annotated[Decimal, Field(ge=-90, le=90, max_digits=9, decimal_places=6)]
Longitude = Annotated[Decimal, Field(ge=-180, le=180, max_digits=9, decimal_places=6)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 \-]{7,20}$")]
Country = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{2}$")]


class AddressCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: text_type(50)
    recipient_name: text_type(100)
    phone_number: Phone
    address_line_1: text_type(200)
    address_line_2: text_type(200, 0) | None = None
    area: text_type(100, 0) | None = None
    city: City
    state: text_type(100)
    postal_code: text_type(12, 3)
    country: Country = "IN"
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    delivery_instructions: text_type(500, 0) | None = None
    is_default: bool = False


class AddressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: text_type(50) | None = None
    recipient_name: text_type(100) | None = None
    phone_number: Phone | None = None
    address_line_1: text_type(200) | None = None
    address_line_2: text_type(200, 0) | None = None
    area: text_type(100, 0) | None = None
    city: City | None = None
    state: text_type(100) | None = None
    postal_code: text_type(12, 3) | None = None
    country: Country | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    delivery_instructions: text_type(500, 0) | None = None
    is_default: bool | None = None

    @model_validator(mode="after")
    def reject_nulls(self) -> Self:
        optional = {"address_line_2", "area", "latitude", "longitude", "delivery_instructions"}
        for name in self.model_fields_set - optional:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class AddressResponse(AddressCreate):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: uuid.UUID


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    diet: Diet | None
    allergens: list[str]
    city: str | None
    default_budget: Decimal | None
    currency: str
    addresses: list[AddressResponse] = []
