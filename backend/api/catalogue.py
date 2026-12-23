from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.dependencies import Database, Shopper
from backend.schemas import Allergens, SearchInput
from backend.services import catalogue
from backend.views import MenuOutput, SearchOutput, show_menu, show_search

router = APIRouter(prefix="/api/restaurants", tags=["catalogue"])


@router.get("")
def search(query: Annotated[SearchInput, Query()], user: Shopper, db: Database) -> SearchOutput:
    filters = catalogue.SearchFilters(**query.model_dump())
    result = catalogue.search_restaurants(db, user, filters)
    return show_search(user, filters, result)


@router.get("/{restaurant_id}/menu")
def menu(
    restaurant_id: str,
    user: Shopper,
    db: Database,
    exclude_allergens: Annotated[Allergens, Query()] = [],  # noqa: B006
) -> MenuOutput:
    restaurant, views = catalogue.get_menu(db, user, restaurant_id, exclude_allergens)
    return show_menu(user, restaurant, views)
