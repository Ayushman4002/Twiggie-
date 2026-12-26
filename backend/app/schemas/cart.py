from pydantic import BaseModel, Field


class AddCartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=100)


class UpdateCartItem(BaseModel):
    quantity: int = Field(ge=1, le=100)