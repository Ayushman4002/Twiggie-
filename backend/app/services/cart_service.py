import logging
logger = logging.getLogger(__name__)
from fastapi import HTTPException
from postgrest.exceptions import APIError
from app.database import supabase


def call_rpc(function_name, parameters):
    try:
        return supabase.rpc(
            function_name, parameters
        ).execute().data

    except APIError as e:
        logger.warning("RPC %s failed (code=%s, message=%s)", function_name, e.code, e.message)
        errors = {
            "BUDGET_EXCEEDED": (400, "Cart exceeds your budget"),
            "DIET_VIOLATION": (400, "Dish violates your diet"),
            "ALLERGEN_VIOLATION": (400, "Dish contains your allergen"),
            "UNKNOWN_ALLERGENS": (400, "Allergen information unavailable"),
            "RESTAURANT_CLOSED": (409, "Restaurant is closed"),
            "DISH_NOT_FOUND": (404, "Dish not found"),
            "CART_NOT_FOUND": (404, "Cart not found"),
            "ITEM_NOT_FOUND": (404, "Item not found"),
            "INVALID_QUANTITY": (400, "Invalid quantity"),
            "WRONG_CITY": (400, "Restaurant is outside your city"),
            "PROFILE_NOT_FOUND": (404, "Profile not found")
        }

        matched = next((key for key in errors if key in str(e.message)), None)
        if matched:
            status, message = errors[matched]
            raise HTTPException(status, message)

        raise HTTPException(500, "Cart operation failed")


def view_cart(user_id):
    return call_rpc("twiggy_v2_view_cart", {
        "p_user_id": user_id
    })


def add_to_cart(user_id, dish_id, quantity, max_total=None):
    call_rpc("twiggy_v2_add_cart_item", {
        "p_user_id": user_id,
        "p_dish_id": dish_id,
        "p_quantity": quantity,
        "p_max_total": max_total
    })

    return view_cart(user_id)


def update_cart_item(user_id, dish_id, quantity, max_total=None):
    call_rpc("twiggy_v2_update_cart_item", {
        "p_user_id": user_id,
        "p_dish_id": dish_id,
        "p_quantity": quantity,
        "p_max_total": max_total
    })

    return view_cart(user_id)


def remove_cart_item(user_id, dish_id):
    call_rpc("twiggy_v2_remove_cart_item", {
        "p_user_id": user_id,
        "p_dish_id": dish_id
    })

    return view_cart(user_id)


def clear_cart(user_id):
    call_rpc("twiggy_v2_clear_cart", {
        "p_user_id": user_id
    })

    return view_cart(user_id)