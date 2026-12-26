from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.api.dependencies import Database, client_ip
from backend.schemas import StrictInput, plain_text
from backend.services import places
from backend.services.rate_limit import enforce_rate_limit

MINUTE = 60
SHORTEST_SEARCH = 3
DAY = 86_400
SEARCHES_PER_MINUTE = 40
SEARCHES_PER_DAY = 400
# The map is a free service for everyone, so all visitors together stay modest too.
SITE_SEARCHES_PER_DAY = 5000

router = APIRouter(prefix="/api/places", tags=["places"])


class PlaceSearch(StrictInput):
    text: plain_text(100, min_length=SHORTEST_SEARCH)


class Spot(StrictInput):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class PlaceOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    detail: str
    city: str | None = Field(description="Empty where Twiggy does not deliver")
    lat: float
    lng: float


def count_search(db: Database, request: Request) -> None:
    ip = client_ip(request)
    enforce_rate_limit(db, f"places:{ip}", SEARCHES_PER_MINUTE, MINUTE)
    enforce_rate_limit(db, f"places-day:{ip}", SEARCHES_PER_DAY, DAY)
    enforce_rate_limit(db, "places-site", SITE_SEARCHES_PER_DAY, DAY)
    # Hand the connection back while the map answers.
    db.close()


# Both are POST, so that an address never ends up in a web address or a log.
@router.post("/search")
def search(body: PlaceSearch, request: Request, db: Database) -> list[PlaceOutput]:
    """Suggest addresses while someone types one. No login, because sign-up needs it."""
    count_search(db, request)
    text = " ".join(body.text.lower().split())
    if len(text) < SHORTEST_SEARCH:
        return []
    return list(places.search_places(text))


@router.post("/here")
def name_spot(body: Spot, request: Request, db: Database) -> list[PlaceOutput]:
    """Turn the shared location into an address the user can check."""
    count_search(db, request)
    # About 10 metres, which is close enough for a delivery and helps the memory above.
    return list(places.name_place(round(body.lat, 4), round(body.lng, 4)))
