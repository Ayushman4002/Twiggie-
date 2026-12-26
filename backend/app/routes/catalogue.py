from fastapi import APIRouter, Depends
from app.routes.auth import get_current_user
from app.schemas.catalogue import RestaurantFilter, MenuFilter
from app.services.catalogue_service import (
    search_restaurants,
    get_menu
)

router = APIRouter(
    prefix="/api/restaurants",
    tags=["Catalogue"]
)


@router.get("")
def restaurants(
    filters: RestaurantFilter = Depends(),
    user_id: str = Depends(get_current_user)
):
    return search_restaurants(user_id, filters)


@router.get("/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    filters: MenuFilter = Depends(),
    user_id: str = Depends(get_current_user)
):
    return get_menu(user_id, restaurant_id, filters)