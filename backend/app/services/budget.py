"""Budget rules on the final payable total (subtotal + delivery fee). Decimal only.

The dataset documents no taxes or other charges, so none are added.
"""
from decimal import Decimal
from typing import Any

from app.services.errors import Conflict

PROFILE_DEFAULT = "PROFILE_DEFAULT"
EXPLICIT_REQUEST = "EXPLICIT_REQUEST"


def active_budget(cart: Any, profile: Any) -> tuple[Decimal | None, str | None]:
    """An explicit request stored on the cart wins; otherwise the live profile default."""
    if cart is not None and cart.budget_source == EXPLICIT_REQUEST:
        return cart.budget_limit, EXPLICIT_REQUEST
    if profile is not None and profile.default_budget is not None:
        return profile.default_budget, PROFILE_DEFAULT
    return None, None  # No budget is ever invented.


def payable_total(rows: list[tuple[Any, Any]], delivery_fee: Decimal) -> Decimal:
    """At CURRENT dish prices; an empty cart costs nothing."""
    if not rows:
        return Decimal("0.00")
    return sum((dish.price * item.quantity for item, dish in rows), Decimal("0")) + delivery_fee


def require_within(budget: Decimal | None, *, current: Decimal, proposed: Decimal) -> None:
    if budget is None or proposed <= budget:
        return
    raise Conflict("This would exceed your budget", code="BUDGET_EXCEEDED", context={
        "active_budget": f"{budget:.2f}", "current_total": f"{current:.2f}",
        "proposed_total": f"{proposed:.2f}", "exceeded_by": f"{proposed - budget:.2f}"})
