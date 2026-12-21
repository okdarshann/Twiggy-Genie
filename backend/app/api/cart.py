from fastapi import APIRouter, Response

from app.api.dependencies import Commerce, CurrentUser, DbSession, Now
from app.schemas.cart import BudgetUpdate, CartItemAdd, CartItemUpdate, CartResponse
from app.services import cart as service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_cart(user: CurrentUser, session: DbSession, now: Now, settings: Commerce):
    return service.view_cart(session, user, now=now, settings=settings)


@router.post("/items", response_model=CartResponse, status_code=201)
def add_item(data: CartItemAdd, user: CurrentUser, session: DbSession, now: Now,
             settings: Commerce):
    return service.add_item(session, user, data.dish_id, data.quantity, now=now,
                            budget=data.budget, settings=settings)


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_item(dish_id: str, data: CartItemUpdate, user: CurrentUser, session: DbSession,
                now: Now, settings: Commerce):
    return service.update_item(session, user, dish_id, data.quantity, now=now,
                               budget=data.budget, settings=settings)


@router.put("/budget", response_model=CartResponse)
def set_budget(data: BudgetUpdate, user: CurrentUser, session: DbSession, now: Now,
               settings: Commerce):
    return service.set_budget(session, user, data.budget, now=now, settings=settings)


@router.delete("/items/{dish_id}", status_code=204)
def remove_item(dish_id: str, user: CurrentUser, session: DbSession):
    service.remove_item(session, user, dish_id)
    return Response(status_code=204)


@router.delete("", status_code=204)
def clear_cart(user: CurrentUser, session: DbSession):
    service.clear_cart(session, user)
    return Response(status_code=204)
