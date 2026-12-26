from pydantic import BaseModel, EmailStr, Field
from typing import Literal

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]


class ProfileData(BaseModel):
    city: str = Field(min_length=1)
    diet: Diet
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, gt=0)


class SignupRequest(ProfileData):
    full_name: str
    email: EmailStr
    password: str = Field(min_length=8)
    address: str
    lat: float | None = None
    lng: float | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class EvalRequest(ProfileData):
    pass