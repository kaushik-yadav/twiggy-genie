import json
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    WithJsonSchema,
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


def read_list_text(value: object) -> object:
    """Some assistants send a list as text, either '["peanut"]' or just 'peanut'."""
    if not isinstance(value, str):
        return value
    if value.strip().lower() in ("", "null", "none"):
        return []
    try:
        parsed = json.loads(value)
    except (ValueError, RecursionError):
        parsed = None
    return parsed if isinstance(parsed, list) else re.split(r"[,;\n]", value)


def reject_true_and_false(value: object) -> object:
    """Python counts true as 1, which would turn a mistake into a price limit of Rs 1."""
    if isinstance(value, bool):
        raise ValueError("Send a number")
    return value


def whole_number(minimum: int, maximum: int):
    """A number type whose range is also published in the tool schemas."""
    limits = Field(ge=minimum, le=maximum)
    return Annotated[int, limits, BeforeValidator(reject_true_and_false)]


def plain_text(max_length: int, min_length: int = 0):
    limits = Field(min_length=min_length, max_length=max_length)
    return Annotated[str, limits, AfterValidator(reject_control_characters)]


def strip_spaces(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


RecordId = plain_text(100)
City = Annotated[str, AfterValidator(parse_city)]
ProfileDiet = Annotated[str, AfterValidator(parse_profile_diet)]
# Assistants see the exact names. Other spellings, such as 'pure veg', still work.
CHAT_DIET_SCHEMA = {"type": "string", "enum": [*PROFILE_DIETS, "vegan"]}
ChatDiet = Annotated[str, AfterValidator(parse_diet), WithJsonSchema(CHAT_DIET_SCHEMA)]
AllergenName = plain_text(40)
Allergens = Annotated[list[AllergenName], Field(max_length=20), AfterValidator(normalise_allergens)]
ChatAllergens = Annotated[Allergens, BeforeValidator(read_list_text)]
Budget = whole_number(1, 100_000)
# Spaces go first, so a name or an address of only spaces is refused.
ShortText = Annotated[plain_text(200, min_length=1), BeforeValidator(strip_spaces)]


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


# The faces the web app can draw.
Avatar = Literal["momo", "samosa", "mango", "idli", "chilli", "chai", "ladoo", "kulfi"]


NewPassword = Annotated[str, Field(min_length=8, max_length=128)]


class SignupInput(StrictInput):
    email: EmailStr
    password: NewPassword
    name: ShortText
    diet: ProfileDiet
    allergens: Allergens = []
    budget: Budget | None = None
    avatar: Avatar = "momo"
    address: AddressInput


class LoginInput(StrictInput):
    email: EmailStr
    password: str = Field(max_length=128)


class PasswordChange(StrictInput):
    old_password: str = Field(max_length=128)
    new_password: NewPassword


class ProfileUpdate(StrictInput):
    """Only the fields that are sent are changed."""

    name: ShortText = None
    diet: ProfileDiet = None
    allergens: Allergens = None
    budget: Budget | None = None
    avatar: Avatar = None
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
    avatar: str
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


class EvalProfile(BaseModel):
    """The profile that automated tests send. Extra fields must not make every test fail."""

    diet: ProfileDiet
    allergens: Annotated[ChatAllergens, BeforeValidator(read_null_as_empty)] = []
    city: City
    budget: Budget | None = None

    @model_validator(mode="before")
    @classmethod
    def refuse_misspelled_allergens(cls, profile: object) -> object:
        """Ignoring 'allergies' would create a user without the protection that was asked for."""
        if isinstance(profile, dict):
            for name in profile:
                if name != "allergens" and re.search("al+erg|intoler", name.lower()):
                    raise ValueError("Send allergies in the field 'allergens'")
        return profile


class EvalToken(BaseModel):
    token: str


class ChatLimits(StrictInput):
    """Limits the user names in chat. They are added to the profile and never replace it."""

    diet: ChatDiet | None = Field(
        default=None,
        description="A diet for the whole order: veg, jain, eggetarian, nonveg or vegan. "
        "Leave it out when the user orders for people with different diets",
    )
    exclude_allergens: ChatAllergens = Field(
        default=[], description="Allergies the user names, for example peanut or dairy"
    )


class SearchInput(ChatLimits):
    query: plain_text(100) | None = Field(
        default=None, description="Dish, cuisine or restaurant name only"
    )
    cuisine: plain_text(40) | None = Field(default=None, description="For example Chinese")
    veg_only: bool = Field(default=False, description="Only show vegetarian dishes this time")
    max_price: whole_number(1, 100_000) | None = Field(
        default=None,
        description="Highest price of one dish in rupees. For a limit on the whole order, also "
        "send max_total to preview_order",
    )
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Restaurant rating")
    max_eta_minutes: whole_number(1, 1000) | None = Field(
        default=None, description="Preparation plus travel"
    )
    min_spice: whole_number(0, 5) | None = Field(default=None, description="4 or more is spicy")
    max_spice: whole_number(0, 5) | None = Field(default=None, description="1 or less is mild")
    include_closed: bool = Field(
        default=False, description="Also show closed restaurants, which cannot take orders"
    )
    sort_by: Literal["best", "rating", "eta", "price"] = Field(
        default="best",
        description="best weighs rating, delivery time and price together. Or best rating, "
        "fastest delivery or lowest price first",
    )
    limit: whole_number(1, 20) = Field(default=10, description="How many restaurants to return")


class AddToCartInput(ChatLimits):
    dish_id: RecordId = Field(description="An id such as D0001, from a search or a menu")
    quantity: whole_number(1, 50) = Field(default=1, description="Added to any already in the cart")
    restaurant_id: RecordId | None = Field(
        default=None, description="Not needed. If sent, the dish must be from this restaurant"
    )
    replace_cart: bool = Field(
        default=False, description="Empty a cart that holds another restaurant's dishes first"
    )


class ChosenLimits(StrictInput):
    """What this chat adds to the account limits. Only the fields that are sent are changed."""

    diet: ChatDiet | None = None
    allergens: Allergens = []
    max_total: whole_number(1, 1_000_000) | None = None


class CartItemUpdate(StrictInput):
    quantity: whole_number(0, 50) = Field(description="0 removes the dish")


class ClearCartInput(StrictInput):
    forget_allergies: bool = Field(
        default=False,
        description="True only when the user takes back an allergy they named in chat. "
        "Otherwise those allergies stay on",
    )


class RemoveAllergyInput(StrictInput):
    allergens: ChatAllergens = Field(
        min_length=1, description="The allergies the user takes back, for example dairy"
    )


class SaveLimitsInput(ChatLimits):
    max_total: whole_number(1, 1_000_000) | None = Field(
        default=None, description="A price limit in rupees for the whole order"
    )
    remove_price_limit: bool = Field(
        default=False, description="True only when the user drops their price limit"
    )
    remove_diet: bool = Field(
        default=False,
        description="True only when the user drops a diet they named in chat, as in 'chicken is "
        "fine now'. Send diet too when they name a new one",
    )

    @model_validator(mode="after")
    def refuse_two_answers(self):
        if self.max_total is not None and self.remove_price_limit:
            raise ValueError("Send max_total or remove_price_limit, not both")
        return self


class PreviewInput(StrictInput):
    max_total: whole_number(1, 1_000_000) | None = Field(
        default=None,
        description="A price limit the user stated. It stays on until they state another, the "
        "order is placed or the cart is cleared",
    )


class PlaceOrderInput(StrictInput):
    confirmation_id: RecordId = Field(description="From the preview the user said yes to")


def join_lines(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


class ChatInput(StrictInput):
    message: Annotated[plain_text(500, min_length=1), BeforeValidator(join_lines)]
    chat_id: RecordId | None = Field(default=None, description="Leave out to start a new chat")
    ask_id: RecordId | None = Field(
        default=None,
        description="From the newest card with a question. Without it, yes does nothing",
    )
    keep_limits: bool = Field(
        default=False, description="A new chat drops the last diet and price limit without this"
    )
    script: Literal["hinglish", "hindi"] = Field(
        default="hinglish", description="The letters Genie writes Hindi in"
    )
    is_call: bool = Field(default=False, description="Spoken in a live call, so answers are short")


class NoInput(StrictInput):
    """For tools that take no arguments."""


class GetMenuInput(ChatLimits):
    restaurant_id: RecordId = Field(description="An id such as R001, from search_restaurants")


class UpdateCartItemInput(CartItemUpdate):
    dish_id: RecordId = Field(description="An id such as D0001 that is already in the cart")


class TrackOrderInput(StrictInput):
    order_id: RecordId | None = Field(default=None, description="Leave out for the latest order")


class CancelOrderInput(StrictInput):
    order_id: RecordId = Field(description="From place_order or track_order")
