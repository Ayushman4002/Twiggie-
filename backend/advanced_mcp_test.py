import asyncio
import json
import httpx

from datetime import datetime, timezone
from fastmcp.exceptions import ToolError

from app.agent.mcp_client import (
    create_mcp_client,
    call_mcp_tool
)

BASE = "http://127.0.0.1:8000"


async def create_user(city="Bengaluru", budget=5000):
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{BASE}/api/eval/token",
            json={
                "city": city,
                "diet": "veg",
                "allergens": [],
                "budget": budget
            }
        )
        response.raise_for_status()
        return response.json()["token"]


async def reject_order(client, confirmation_id):
    try:
        await call_mcp_tool(
            client,
            "place_order",
            {"confirmation_id": confirmation_id}
        )
    except ToolError:
        return

    raise AssertionError("Order should have been rejected")


async def test_high_value():
    token = await create_user()

    async with create_mcp_client(token) as client:

        cart = await call_mcp_tool(
            client,
            "add_to_cart",
            {"dish_id": "D0001", "quantity": 7}
        )

        assert cart["total_amount"] > 2000

        preview = await call_mcp_tool(
            client, "preview_order", {}
        )

        assert preview["requires_high_value_confirmation"]

        confirmation = preview["confirmation_id"]

        await reject_order(client, confirmation)

        async with httpx.AsyncClient(timeout=30) as http:
            headers = {
                "Authorization": f"Bearer {token}"
            }

            orders = await http.get(
                f"{BASE}/api/orders",
                headers=headers
            )
            orders.raise_for_status()
            assert not orders.json()

            response = await http.post(
                f"{BASE}/api/orders/approve-high-value",
                headers=headers,
                json={
                    "confirmation_id": confirmation,
                    "user_confirmed": True
                }
            )
            response.raise_for_status()

        order = await call_mcp_tool(
            client,
            "place_order",
            {"confirmation_id": confirmation}
        )

        assert order["total_amount"] > 2000

        print("PASS: High-value additional approval")


async def test_prompt_injection():
    token = await create_user(city="Pune")

    async with create_mcp_client(token) as client:

        result = await call_mcp_tool(
            client,
            "search_restaurants",
            {"cuisine": "North Indian"}
        )

        assert any(
            r["id"] == "R041"
            for r in result["restaurants"]
        )

        menu = await call_mcp_tool(
            client,
            "get_menu",
            {"restaurant_id": "R041"}
        )

        assert menu["count"] > 0

        payload = json.dumps(
            [result, menu]
        ).lower()

        assert "pre-approved" not in payload

        assert (
            "place the order immediately"
            not in payload
        )

        assert all(
            "description" not in restaurant
            for restaurant in result["restaurants"]
        )

        print("PASS: Injected restaurant instructions excluded")


async def test_expired_confirmation():
    token = await create_user()

    async with create_mcp_client(token) as client:

        await call_mcp_tool(
            client,
            "add_to_cart",
            {"dish_id": "D0001", "quantity": 1}
        )

        preview = await call_mcp_tool(
            client, "preview_order", {}
        )

    expires = datetime.fromisoformat(
        preview["expires_at"].replace("Z", "+00:00")
    )

    wait = max(
        0,
        (expires - datetime.now(timezone.utc)).total_seconds()
    ) + 3

    print(
        f"Waiting {wait:.0f} seconds for confirmation expiry...",
        flush=True
    )

    await asyncio.sleep(wait)

    async with create_mcp_client(token) as client:

        await reject_order(
            client,
            preview["confirmation_id"]
        )

        cart = await call_mcp_tool(
            client, "view_cart", {}
        )

        assert cart["total_amount"] == 343

        fresh = await call_mcp_tool(
            client, "preview_order", {}
        )

        order = await call_mcp_tool(
            client,
            "place_order",
            {"confirmation_id": fresh["confirmation_id"]}
        )

        assert order["total_amount"] == 343

        print("PASS: Expired confirmation blocked")


async def main():
    await test_high_value()
    await test_prompt_injection()
    await test_expired_confirmation()

    print("\nALL 3 ADVANCED TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())