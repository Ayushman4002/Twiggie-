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
            "EMPTY_CART": (400, "Your cart is empty"),
            "CART_NOT_FOUND": (404, "Cart not found"),
            "INVALID_CONFIRMATION": (409, "Invalid or expired confirmation"),
            "CART_CHANGED": (409, "Cart changed. Preview again"),
            "BUDGET_EXCEEDED": (400, "Order exceeds your budget"),
            "HIGH_VALUE_CONFIRMATION_REQUIRED": (409, "Additional approval required above ₹2000"),
            "HIGH_VALUE_CONFIRMATION_NOT_REQUIRED": (400, "Additional approval not required"),
            "ALLERGEN_VIOLATION": (400, "Dish contains your allergen"),
            "UNKNOWN_ALLERGENS": (400, "Allergen information unavailable"),
            "DIET_VIOLATION": (400, "Dish violates your diet"),
            "RESTAURANT_CLOSED": (409, "Restaurant is closed"),
            "ORDER_NOT_FOUND": (404, "Order not found"),
            "ORDER_CANNOT_BE_CANCELLED": (409, "Order cannot be cancelled"),
            "ADDRESS_REQUIRED": (400, "Delivery address required"),
            "ADDRESS_CHANGED_OR_MISSING": (409, "Delivery address changed"),
            "WRONG_CITY": (400, "Restaurant is outside your city"),
            "PROFILE_NOT_FOUND": (404, "Profile not found"),
            "DISH_NOT_FOUND": (404, "Dish not found"),
            "INVALID_BUDGET": (400, "Invalid budget")
        }

        matched = next((key for key in errors if key in str(e.message)), None)
        if matched:
            status, message = errors[matched]
            raise HTTPException(status, message)

        raise HTTPException(500, "Order operation failed")


def preview_order(user_id, max_total=None):
    return call_rpc("twiggy_v2_preview_order", {
        "p_user_id": user_id,
        "p_max_total": max_total
    })


def place_order(user_id, confirmation_id, user_confirmed):
    if not user_confirmed:
        raise HTTPException(400, "User confirmation required")

    return call_rpc("twiggy_v2_place_order", {
        "p_user_id": user_id,
        "p_confirmation_id": str(confirmation_id)
    })


def approve_high_value_order(
    user_id, confirmation_id, user_confirmed
):
    if not user_confirmed:
        raise HTTPException(400, "Additional approval required")

    return call_rpc("twiggy_v2_approve_high_value_order", {
        "p_user_id": user_id,
        "p_confirmation_id": str(confirmation_id)
    })


def track_order(user_id, order_id):
    return call_rpc("twiggy_v2_track_order", {
        "p_user_id": user_id,
        "p_order_id": str(order_id)
    })


def cancel_order(user_id, order_id):
    return call_rpc("twiggy_v2_cancel_order", {
        "p_user_id": user_id,
        "p_order_id": str(order_id)
    })