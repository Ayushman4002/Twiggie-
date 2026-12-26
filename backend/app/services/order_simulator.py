import asyncio
import logging
from app.database import supabase

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY"
]


def update_order_statuses():
    last_id = None

    while True:
        query = (
            supabase.table("orders")
            .select("id")
            .in_("status", ACTIVE_STATUSES)
            .order("id")
            .limit(100)
        )

        if last_id is not None:
            query = query.gt("id", last_id)

        orders = query.execute().data

        if not orders:
            break

        for order in orders:
            try:
                supabase.rpc("twiggy_v2_advance_order_status", {
                    "p_order_id": order["id"]
                }).execute()

            except Exception:
                logger.exception("Order status update failed")

        last_id = orders[-1]["id"]

        if len(orders) < 100:
            break


async def order_simulator():
    while True:
        try:
            await asyncio.to_thread(update_order_statuses)

        except Exception:
            logger.exception("Order simulator failed")

        await asyncio.sleep(5)