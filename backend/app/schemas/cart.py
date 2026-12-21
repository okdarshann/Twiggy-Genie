import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.schemas.catalog import Money
from app.schemas.profile import Budget

Quantity = Field(ge=1, le=99)


class CartItemAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(min_length=1, max_length=200)
    quantity: StrictInt = Quantity
    budget: Budget | None = None  # Only a budget the user explicitly stated.


class CartItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: StrictInt = Quantity
    budget: Budget | None = None


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    budget: Budget


class CartRestaurant(BaseModel):
    id: str
    name: str
    city: str
    is_accepting_orders: bool


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: Money  # Price when the line was first added.
    current_unit_price: Money
    price_changed: bool
    line_total: Money
    profile_compatible: bool  # False if the profile changed after this was added.


class CartResponse(BaseModel):
    cart_id: uuid.UUID | None
    version: int | None
    restaurant: CartRestaurant | None
    items: list[CartLine]
    subtotal: Money
    currency: str = "INR"
    delivery_fee: Money = Decimal("0")
    payable_total: Money = Decimal("0")  # Current prices + delivery fee.
    active_budget: Money | None = None
    budget_source: str | None = None
    remaining_budget: Money | None = None
