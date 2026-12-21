from fastapi import APIRouter, Response

from app.api.dependencies import CurrentUser, DbSession, Now
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartResponse
from app.services import cart as service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_cart(user: CurrentUser, session: DbSession, now: Now):
    return service.view_cart(session, user, now=now)


@router.post("/items", response_model=CartResponse, status_code=201)
def add_item(data: CartItemAdd, user: CurrentUser, session: DbSession, now: Now):
    return service.add_item(session, user, data.dish_id, data.quantity, now=now)


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_item(dish_id: str, data: CartItemUpdate, user: CurrentUser, session: DbSession,
                now: Now):
    return service.update_item(session, user, dish_id, data.quantity, now=now)


@router.delete("/items/{dish_id}", status_code=204)
def remove_item(dish_id: str, user: CurrentUser, session: DbSession):
    service.remove_item(session, user, dish_id)
    return Response(status_code=204)


@router.delete("", status_code=204)
def clear_cart(user: CurrentUser, session: DbSession):
    service.clear_cart(session, user)
    return Response(status_code=204)
