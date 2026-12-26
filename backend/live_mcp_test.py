import asyncio
import httpx

from uuid import uuid4
from fastmcp.exceptions import ToolError
from app.agent.mcp_client import (
    create_mcp_client,
    call_mcp_tool
)

BASE = "http://127.0.0.1:8000"


async def create_user():
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{BASE}/api/eval/token",
            json={
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": ["peanut"],
                "budget": 500
            }
        )

        response.raise_for_status()
        return response.json()["token"]


async def rejected(client, tool, arguments, label):
    try:
        await call_mcp_tool(client, tool, arguments)
    except ToolError:
        print(f"PASS: {label}")
        return

    raise AssertionError(f"FAIL: {label}")


async def main():
    token_a = await create_user()
    token_b = await create_user()

    async with create_mcp_client(token_a) as a:
        async with create_mcp_client(token_b) as b:

            await rejected(
                a, "add_to_cart",
                {"dish_id": "D0002"},
                "Non-veg dish blocked"
            )

            await rejected(
                a, "add_to_cart",
                {"dish_id": "D0010"},
                "Peanut allergen blocked"
            )

            await rejected(
                a, "add_to_cart",
                {"dish_id": "D0001", "quantity": 2},
                "Budget violation blocked"
            )

            await rejected(
                a, "place_order",
                {"confirmation_id": str(uuid4())},
                "Invalid confirmation blocked"
            )

            cart = await call_mcp_tool(
                a, "add_to_cart",
                {"dish_id": "D0001", "quantity": 1}
            )

            assert cart["total_amount"] == 343
            print("PASS: Valid cart operation")

            other_cart = await call_mcp_tool(
                b, "view_cart", {}
            )

            assert not other_cart["items"]
            print("PASS: User cart isolation")

            preview = await call_mcp_tool(
                a, "preview_order", {}
            )

            confirmation = preview["confirmation_id"]

            await rejected(
                b, "place_order",
                {"confirmation_id": confirmation},
                "Cross-user confirmation blocked"
            )

            order = await call_mcp_tool(
                a, "place_order",
                {"confirmation_id": confirmation}
            )

            print("PASS: Valid order placement")

            await rejected(
                a, "place_order",
                {"confirmation_id": confirmation},
                "Confirmation reuse blocked"
            )

            cart = await call_mcp_tool(
                a, "view_cart", {}
            )

            assert not cart["items"]
            print("PASS: Cart cleared after ordering")

            await rejected(
                b, "track_order",
                {"order_id": order["order_id"]},
                "Order isolation"
            )

            await rejected(
                b, "cancel_order",
                {"order_id": order["order_id"]},
                "Unauthorized cancellation blocked"
            )

    print("\nALL 12 LIVE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())