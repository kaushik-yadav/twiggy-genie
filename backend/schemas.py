from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    model_validator,
)

from backend.errors import TwiggyError
from backend.geo import find_city
from backend.services.allergens import normalise_allergens
from backend.services.policy import PROFILE_DIETS, normalise_diet


def parse_city(text: str) -> str:
    city = find_city(text)
    if city is None:
        raise ValueError("Twiggy delivers in Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune")
    return city


def parse_diet(text: str) -> str:
    try:
        return normalise_diet(text)
    except TwiggyError as error:
        raise ValueError(error.message) from error


def parse_profile_diet(text: str) -> str:
    diet = parse_diet(text)
    if diet not in PROFILE_DIETS:
        raise ValueError(f"A profile diet must be one of: {', '.join(PROFILE_DIETS)}")
    return diet


def reject_control_characters(text: str) -> str:
    """Postgres cannot store NUL characters, and the others have no honest use here."""
    for character in text:
        is_control = ord(character) < 32 or ord(character) == 127
        is_broken_unicode = 0xD800 <= ord(character) <= 0xDFFF
        if is_control or is_broken_unicode:
            raise ValueError("Control characters are not allowed")
    return text


def read_null_as_empty(value: object) -> object:
    return [] if value is None else value


PlainText = Annotated[str, AfterValidator(reject_control_characters)]
RecordId = Annotated[PlainText, Field(max_length=100)]
City = Annotated[str, AfterValidator(parse_city)]
ProfileDiet = Annotated[str, AfterValidator(parse_profile_diet)]
ChatDiet = Annotated[str, AfterValidator(parse_diet)]
AllergenName = Annotated[PlainText, Field(max_length=40)]
Allergens = Annotated[list[AllergenName], Field(max_length=20), AfterValidator(normalise_allergens)]
Budget = Annotated[int, Field(gt=0, le=100_000)]
ShortText = Annotated[PlainText, Field(min_length=1, max_length=200)]


class StrictInput(BaseModel):
    """Reject unknown fields, so a misspelled 'allergies' is never silently ignored."""

    model_config = ConfigDict(extra="forbid")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | list


class ErrorOutput(BaseModel):
    """The shape of every error response."""

    error: ErrorDetail


class AddressInput(StrictInput):
    line: ShortText
    city: City
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def require_both_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Send both lat and lng, or neither")
        return self


class SignupInput(StrictInput):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: ShortText
    diet: ProfileDiet
    allergens: Allergens = []
    budget: Budget | None = None
    address: AddressInput


class LoginInput(StrictInput):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileUpdate(StrictInput):
    """Only the fields that are sent are changed."""

    name: ShortText = None
    diet: ProfileDiet = None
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


class TokenInput(StrictInput):
    label: ShortText = "MCP client"


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    created_at: datetime
    expires_at: datetime


class NewToken(TokenInfo):
    token: str


class EvalProfile(StrictInput):
    """The profile that automated tests send to get a fresh user."""

    diet: ProfileDiet
    allergens: Annotated[Allergens, BeforeValidator(read_null_as_empty)] = []
    city: City
    budget: Budget | None = None


class EvalToken(BaseModel):
    token: str


class SearchInput(StrictInput):
    query: PlainText | None = Field(
        default=None, max_length=100, description="Dish, cuisine or restaurant name only"
    )
    cuisine: PlainText | None = Field(
        default=None, max_length=40, description="For example Chinese"
    )
    veg_only: bool = False
    max_price: int | None = Field(
        default=None, gt=0, le=100_000, description="Highest dish price in rupees"
    )
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Restaurant rating")
    max_eta_minutes: int | None = Field(
        default=None, gt=0, le=1000, description="Preparation plus travel"
    )
    min_spice: int | None = Field(default=None, ge=0, le=5, description="4 or more is spicy")
    max_spice: int | None = Field(default=None, ge=0, le=5, description="1 or less is mild")
    diet: ChatDiet | None = Field(default=None, description="Added to the profile's diet")
    exclude_allergens: Allergens = Field(default=[], description="Added to the profile's allergens")
    include_closed: bool = False
    sort_by: Literal["rating", "eta", "price"] = "rating"
    limit: int = Field(default=10, ge=1, le=20)


class MenuInput(StrictInput):
    diet: ChatDiet | None = Field(default=None, description="Added to the profile's diet")
    exclude_allergens: Allergens = Field(default=[], description="Added to the profile's allergens")


class AddToCartInput(StrictInput):
    dish_id: RecordId
    quantity: int = Field(default=1, ge=1, le=50)
    diet: ChatDiet | None = None
    exclude_allergens: Allergens = []
    replace_cart: bool = False


class CartItemUpdate(StrictInput):
    quantity: int = Field(ge=0, le=50, description="0 removes the dish")


class PreviewInput(StrictInput):
    max_total: int | None = Field(
        default=None, gt=0, le=1_000_000, description="A limit the user stated"
    )


class PlaceOrderInput(StrictInput):
    confirmation_id: RecordId


class NoInput(StrictInput):
    """For tools that take no arguments."""


class GetMenuInput(MenuInput):
    restaurant_id: RecordId = Field(description="An id such as R001, from search_restaurants")


class UpdateCartItemInput(CartItemUpdate):
    dish_id: RecordId = Field(description="An id such as D0001 that is already in the cart")


class TrackOrderInput(StrictInput):
    order_id: RecordId | None = Field(default=None, description="Leave out for the latest order")


class CancelOrderInput(StrictInput):
    order_id: RecordId
