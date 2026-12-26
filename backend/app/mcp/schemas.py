from pydantic import BaseModel


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float | None = None
    is_open: bool
    distance_km: float | None = None
    eta_is_approximate: bool = False
    matching_dishes: int
    minimum_price: int
    estimated_eta_minutes: int | None = None


class RestaurantResult(BaseModel):
    count: int
    restaurants: list[Restaurant]


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float | None = None
    estimated_eta_minutes: int | None = None


class MenuResult(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    distance_km: float | None = None
    eta_is_approximate: bool = False
    count: int
    dishes: list[Dish]


class CartItem(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    quantity: int
    unit_price: int
    subtotal: int


class CartResult(BaseModel):
    cart_id: str | None
    version: int
    items: list[CartItem]
    total_amount: int


class PreviewResult(BaseModel):
    confirmation_id: str
    expires_at: str
    cart_version: int
    items: list[CartItem]
    total_amount: int
    delivery_address: str
    requires_high_value_confirmation: bool


class OrderItem(BaseModel):
    dish_id: str
    quantity: int
    unit_price: int


class OrderResult(BaseModel):
    order_id: str
    status: str
    total_amount: int
    items: list[OrderItem]


class TrackingResult(OrderResult):
    delivery_address: str
    created_at: str
    updated_at: str


class CancelResult(BaseModel):
    order_id: str
    status: str