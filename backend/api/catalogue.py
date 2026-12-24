from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.dependencies import Database, Shopper
from backend.schemas import ChatLimits, RecordId, SearchInput
from backend.services import catalogue
from backend.views import MenuOutput, SearchOutput, show_menu, show_search

router = APIRouter(prefix="/api/restaurants", tags=["catalogue"])


@router.get("")
def search(query: Annotated[SearchInput, Query()], user: Shopper, db: Database) -> SearchOutput:
    filters = catalogue.SearchFilters(**query.model_dump())
    result = catalogue.search_restaurants(db, user, filters)
    return show_search(user, result)


@router.get("/{restaurant_id}/menu")
def menu(
    restaurant_id: RecordId, query: Annotated[ChatLimits, Query()], user: Shopper, db: Database
) -> MenuOutput:
    restaurant, views, limits = catalogue.get_menu(
        db, user, restaurant_id, query.diet, query.exclude_allergens
    )
    return show_menu(restaurant, views, limits)
