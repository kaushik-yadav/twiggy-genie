import asyncio
import logging
from threading import Thread

from sqlalchemy import select

from backend.agent.llm import openai_client
from backend.agent.tools import connect_own_tools
from backend.database import SessionLocal, read_only
from backend.models import Restaurant
from backend.services.catalogue import load_city_dishes

logger = logging.getLogger(__name__)


async def list_own_tools() -> None:
    async with connect_own_tools(""):
        pass


def warm_up() -> None:
    """Load what the first message needs, while the user is still opening the page."""
    try:
        with SessionLocal() as db:
            read_only(db)
            for city in db.scalars(select(Restaurant.city).distinct()).all():
                load_city_dishes(db, city)
        openai_client()
        asyncio.run(list_own_tools())
    except Exception:
        # Nothing is lost, because each part is loaded again when it is needed.
        logger.exception("The server could not warm up")


def start_warm_up() -> None:
    Thread(target=warm_up, daemon=True).start()
