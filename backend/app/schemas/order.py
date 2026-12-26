from uuid import UUID
from pydantic import BaseModel, Field, StrictBool


class PreviewOrder(BaseModel):
    max_total: int | None = Field(default=None, gt=0)


class PlaceOrder(BaseModel):
    confirmation_id: UUID
    user_confirmed: StrictBool = False


class HighValueApproval(BaseModel):
    confirmation_id: UUID
    user_confirmed: StrictBool = False