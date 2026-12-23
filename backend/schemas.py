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
