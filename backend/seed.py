import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from backend.database import SessionLocal, engine
from backend.models import Base, Dish, Restaurant

DATA_FOLDER = Path(__file__).parent / "data"


def load_rows(file_name: str) -> list[dict]:
    text = (DATA_FOLDER / file_name).read_text(encoding="utf-8")
    return json.loads(text)


def upsert(db, model, rows: list[dict]) -> None:
    """Insert all rows in one statement, or update them when the id already exists."""
    statement = insert(model).values(rows)
    updates = {column: statement.excluded[column] for column in rows[0] if column != "id"}
    db.execute(statement.on_conflict_do_update(index_elements=["id"], set_=updates))


def seed() -> None:
    """Create missing tables and load the dataset. Safe to run again."""
    Base.metadata.create_all(engine)
    restaurants = load_rows("restaurants.json")
    dishes = load_rows("dishes.json")
    with SessionLocal() as db:
        upsert(db, Restaurant, restaurants)
        upsert(db, Dish, dishes)
        db.commit()
    print(f"Seeded {len(restaurants)} restaurants and {len(dishes)} dishes")


if __name__ == "__main__":
    seed()
