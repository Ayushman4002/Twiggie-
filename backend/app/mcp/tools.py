import asyncio

from uuid import UUID
from typing import Annotated, Literal
from pydantic import Field
from fastapi import HTTPException
from fastmcp.exceptions import ToolError

from app.mcp.auth import get_mcp_user
from app.mcp.schemas import (
    RestaurantResult,
    MenuResult,
    CartResult,
    PreviewResult,
    OrderResult,
    TrackingResult,
    CancelResult
)

from app.schemas.catalogue import RestaurantFilter, MenuFilter

from app.services import (
    catalogue_service,
    cart_service,
    order_service
)


async def execute(service, *args):

    try:
        return await asyncio.to_thread(service, *args)

    except HTTPException as e:
        raise ToolError(str(e.detail)) from None


def register_tools(mcp):

    @mcp.tool()
    async def search_restaurants(
        cuisine: str | None = None,
        dish_name: str | None = None,
        min_spice_level: Annotated[int | None, Field(ge=1, le=5)] = None,
        min_rating: Annotated[
            float | None, Field(ge=0, le=5)
        ] = None,
        max_price: Annotated[
            int | None, Field(gt=0)
        ] = None,
        max_eta_minutes: Annotated[
            int | None, Field(gt=0)
        ] = None
    ) -> RestaurantResult:
        """Search open restaurants matching the user's profile,
        cuisine, budget, rating and delivery ETA."""

        user_id = get_mcp_user()

        filters = RestaurantFilter(
            cuisine=cuisine,
            dish_name=dish_name,
            min_spice_level=min_spice_level,
            max_eta_minutes=max_eta_minutes,
            min_rating=min_rating,
            max_price=max_price,
            open_only=True
        )

        result = await execute(
            catalogue_service.search_restaurants,
            user_id,
            filters
        )

        if max_eta_minutes is not None:

            result["restaurants"] = [
                r for r in result["restaurants"]
                if r["estimated_eta_minutes"] is not None
                and r["estimated_eta_minutes"] <= max_eta_minutes
            ]

            result["count"] = len(result["restaurants"])

        return RestaurantResult.model_validate(result)


    @mcp.tool()
    async def get_menu(
        restaurant_id: str,
        max_price: Annotated[
            int | None, Field(gt=0)
        ] = None,
        spice_level: Annotated[
            int | None, Field(ge=1, le=5)
        ] = None,
        min_spice_level: Annotated[
            int | None, Field(ge=1, le=5)
        ] = None,
        max_eta_minutes: Annotated[
            int | None, Field(gt=0)
        ] = None,
        search: str | None = None
    ) -> MenuResult:
        """Find dishes compatible with the user's dietary
        and allergen restrictions. Spice level ranges from 1 to 5."""

        user_id = get_mcp_user()

        filters = MenuFilter(
            max_price=max_price,
            spice_level=spice_level,
            search=search
        )

        result = await execute(
            catalogue_service.get_menu,
            user_id,
            restaurant_id,
            filters
        )

        dishes = result["dishes"]

        if min_spice_level is not None:

            dishes = [
                d for d in dishes
                if d["spice_level"] >= min_spice_level
            ]

        if max_eta_minutes is not None:

            dishes = [
                d for d in dishes
                if d["estimated_eta_minutes"] is not None
                and d["estimated_eta_minutes"] <= max_eta_minutes
            ]

        result["dishes"] = dishes
        result["count"] = len(dishes)

        return MenuResult.model_validate(result)


    @mcp.tool()
    async def add_to_cart(
        dish_id: str | None = None,
        quantity: Annotated[
            int, Field(ge=1, le=100)
        ] = 1,
        max_total: Annotated[int | None, Field(gt=0)] = None,
        action: Literal[
            "add", "update", "remove", "clear"
        ] = "add"
    ) -> CartResult:
        """Manage the user's cart. Add increments quantity,
        update sets quantity, remove deletes an item,
        and clear empties the entire cart."""

        user_id = get_mcp_user()

        if action != "clear" and not dish_id:
            raise ToolError("Dish ID is required")

        if action == "add":

            result = await execute(
                cart_service.add_to_cart,
                user_id,
                dish_id,
                quantity,
                max_total
            )

        elif action == "update":

            result = await execute(
                cart_service.update_cart_item,
                user_id,
                dish_id,
                quantity,
                max_total
            )

        elif action == "remove":

            result = await execute(
                cart_service.remove_cart_item,
                user_id,
                dish_id
            )

        else:

            result = await execute(
                cart_service.clear_cart,
                user_id
            )

        return CartResult.model_validate(result)


    @mcp.tool()
    async def view_cart() -> CartResult:
        """View the authenticated user's cart and total price."""

        result = await execute(
            cart_service.view_cart,
            get_mcp_user()
        )

        return CartResult.model_validate(result)


    @mcp.tool()
    async def preview_order(
        max_total: Annotated[
            int | None, Field(gt=0)
        ] = None
    ) -> PreviewResult:
        """Preview the cart and generate a temporary confirmation ID.
        Never increase the spending limit without user permission.
        Show the preview and wait for user approval."""

        result = await execute(
            order_service.preview_order,
            get_mcp_user(),
            max_total
        )

        return PreviewResult.model_validate(result)


    @mcp.tool()
    async def place_order(
        confirmation_id: UUID
    ) -> OrderResult:
        """Place an order using a valid confirmation ID.
        Call ONLY after the user explicitly approves the preview.
        Orders above ₹2000 require separate additional approval."""

        result = await execute(
            order_service.place_order,
            get_mcp_user(),
            confirmation_id,
            True
        )

        return OrderResult.model_validate(result)


    @mcp.tool()
    async def track_order(
        order_id: UUID
    ) -> TrackingResult:
        """Track an order belonging to the authenticated user."""

        result = await execute(
            order_service.track_order,
            get_mcp_user(),
            order_id
        )

        return TrackingResult.model_validate(result)


    @mcp.tool()
    async def cancel_order(
        order_id: UUID
    ) -> CancelResult:
        """Cancel an eligible order belonging to the authenticated user.
        Call only when the user requests cancellation."""

        result = await execute(
            order_service.cancel_order,
            get_mcp_user(),
            order_id
        )

        return CancelResult.model_validate(result)