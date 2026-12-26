from fastapi import APIRouter, Depends
from app.routes.auth import get_current_user
from app.schemas.cart import AddCartItem, UpdateCartItem

from app.services.cart_service import (
    add_to_cart,
    view_cart,
    update_cart_item,
    remove_cart_item,
    clear_cart
)

router = APIRouter(
    prefix="/api/cart",
    tags=["Cart"]
)


@router.post("/add")
def add_item(
    data: AddCartItem,
    user_id: str = Depends(get_current_user)
):
    return add_to_cart(
        user_id, data.dish_id, data.quantity
    )


@router.get("")
def get_cart(user_id: str = Depends(get_current_user)):
    return view_cart(user_id)


@router.patch("/items/{dish_id}")
def update_item(
    dish_id: str,
    data: UpdateCartItem,
    user_id: str = Depends(get_current_user)
):
    return update_cart_item(
        user_id, dish_id, data.quantity
    )


@router.delete("/items/{dish_id}")
def remove_item(
    dish_id: str,
    user_id: str = Depends(get_current_user)
):
    return remove_cart_item(user_id, dish_id)


@router.delete("")
def empty_cart(user_id: str = Depends(get_current_user)):
    return clear_cart(user_id)