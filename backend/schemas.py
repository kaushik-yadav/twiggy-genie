from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from backend.geo import find_city
from backend.services.policy import normalise_allergens, normalise_diet


def parse_city(text: str) -> str:
    city = find_city(text)
    if city is None:
        raise ValueError("Twiggy delivers in Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune")
    return city


def parse_diet(text: str) -> str:
    diet = normalise_diet(text)
    if diet is None:
        raise ValueError("Diet must be veg, jain, eggetarian or nonveg")
    return diet


City = Annotated[str, AfterValidator(parse_city)]
Diet = Annotated[str, AfterValidator(parse_diet)]
AllergenName = Annotated[str, Field(max_length=40)]
Allergens = Annotated[list[AllergenName], Field(max_length=20), AfterValidator(normalise_allergens)]
Budget = Annotated[int, Field(gt=0, le=100_000)]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]


class AddressInput(BaseModel):
    line: ShortText
    city: City
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class SignupInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: ShortText
    diet: Diet
    allergens: Allergens = []
    budget: Budget | None = None
    address: AddressInput


class LoginInput(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileUpdate(BaseModel):
    """Only the fields that are sent are changed."""

    name: ShortText = None
    diet: Diet = None
    allergens: Allergens = None
    budget: Budget | None = None
    address: AddressInput = None


class AddressOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    line: str
    city: str
    lat: float
    lng: float


class ProfileOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    budget: int | None
    address: AddressOutput


class TokenInput(BaseModel):
    label: ShortText = "MCP client"


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    created_at: datetime
    expires_at: datetime


class NewToken(TokenInfo):
    token: str


class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(
        default=None, max_length=100, description="Dish, cuisine or restaurant name"
    )
    cuisine: str | None = Field(default=None, max_length=40, description="For example Chinese")
    veg_only: bool = False
    max_price: int | None = Field(default=None, gt=0, description="Highest dish price in rupees")
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Restaurant rating")
    max_eta_minutes: int | None = Field(default=None, gt=0, description="Preparation plus travel")
    min_spice: int | None = Field(default=None, ge=0, le=5, description="4 or more is spicy")
    max_spice: int | None = Field(default=None, ge=0, le=5, description="1 or less is mild")
    exclude_allergens: Allergens = Field(default=[], description="Added to the profile's allergens")
    include_closed: bool = False
    sort_by: Literal["rating", "eta", "price"] = "rating"
    limit: int = Field(default=10, ge=1, le=20)
