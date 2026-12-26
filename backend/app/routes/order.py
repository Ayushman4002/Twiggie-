from uuid import UUID
from fastapi import APIRouter, Depends
from app.routes.auth import get_current_user
from app.database import supabase

from app.schemas.order import (
    PreviewOrder,
    PlaceOrder,
    HighValueApproval
)

from app.services.order_service import (
    preview_order,
    place_order,
    approve_high_value_order,
    track_order,
    cancel_order
)

router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"]
)


@router.post("/preview")
def preview(
    data: PreviewOrder,
    user_id: str = Depends(get_current_user)
):
    return preview_order(user_id, data.max_total)


@router.post("/approve-high-value")
def approve(
    data: HighValueApproval,
    user_id: str = Depends(get_current_user)
):
    return approve_high_value_order(
        user_id,
        data.confirmation_id,
        data.user_confirmed
    )


@router.post("/place")
def place(
    data: PlaceOrder,
    user_id: str = Depends(get_current_user)
):
    return place_order(
        user_id,
        data.confirmation_id,
        data.user_confirmed
    )


@router.get("")
def list_orders(user_id: str = Depends(get_current_user)):
    rows = supabase.table("orders").select("id,status,total_amount,created_at").eq("user_id",str(user_id)).order("created_at",desc=True).limit(50).execute().data
    return [{"order_id":r["id"],"status":r["status"],"total_amount":r["total_amount"],"created_at":r["created_at"]} for r in rows]


@router.get("/{order_id}")
def track(
    order_id: UUID,
    user_id: str = Depends(get_current_user)
):
    return track_order(user_id, order_id)


@router.post("/{order_id}/cancel")
def cancel(
    order_id: UUID,
    user_id: str = Depends(get_current_user)
):
    return cancel_order(user_id, order_id)