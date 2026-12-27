from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from backend.api.dependencies import Database, Shopper
from backend.database import read_only
from backend.schemas import ChatLimits, RecordId, SearchInput, StrictInput
from backend.services import catalogue
from backend.services.policy import PROFILE_DIETS, FoodLimits
from backend.views import MenuOutput, SearchOutput, show_menu, show_search

ALLERGEN_CHOICES = (
    "peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "fish", "shellfish", "sesame", "mustard"
)  # fmt: skip

router = APIRouter(prefix="/api/restaurants", tags=["catalogue"])
# The dishes never change while the app runs, so each answer is worked out once.
known_counts: dict[tuple, "FitOutput"] = {}


class FitOutput(BaseModel):
    fitting: int
    total: int
    dishes: list[str] = Field(description="The different dishes that fit, without their sizes")


# Only listed names, so that nobody can fill the memory above with made-up ones.
class FitInput(StrictInput):
    diet: Literal[PROFILE_DIETS] = "nonveg"
    allergens: list[Literal[ALLERGEN_CHOICES]] = Field(default=[], max_length=10)


@router.get("/fit")
def count_fit(choice: Annotated[FitInput, Query()], db: Database) -> FitOutput:
    """Shown while someone signs up, so there is no login yet."""
    key = (choice.diet, tuple(sorted(set(choice.allergens))))
    if key not in known_counts:
        limits = FoodLimits(diets=(choice.diet,), allergens=key[1])
        fitting, total = catalogue.list_fitting_dishes(db, limits)
        names = sorted({name.split(" (")[0] for name in fitting})
        known_counts[key] = FitOutput(fitting=len(fitting), total=total, dishes=names)
    return known_counts[key]


@router.get("")
def search(query: Annotated[SearchInput, Query()], user: Shopper, db: Database) -> SearchOutput:
    filters = catalogue.SearchFilters(**query.model_dump())
    read_only(db)
    result = catalogue.search_restaurants(db, user, filters)
    return show_search(user, result, filters)


@router.get("/{restaurant_id}/menu")
def menu(
    restaurant_id: RecordId, query: Annotated[ChatLimits, Query()], user: Shopper, db: Database
) -> MenuOutput:
    read_only(db)
    restaurant, views, limits = catalogue.get_menu(
        db, user, restaurant_id, query.diet, query.exclude_allergens
    )
    return show_menu(restaurant, views, limits)
