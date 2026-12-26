from pydantic import BaseModel, Field

class RestaurantFilter(BaseModel):
    cuisine: str | None = None
    dish_name: str | None = Field(default=None, max_length=100)
    max_eta_minutes: int | None = Field(default=None, gt=0)
    min_spice_level: int | None = Field(default=None, ge=1, le=5)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    open_only: bool = True
    max_price: int | None = Field(default=None, gt=0)

class MenuFilter(BaseModel):
    max_price: int | None = Field(default=None, gt=0)
    spice_level: int | None = None
    search: str | None = None