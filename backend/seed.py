import json
from pathlib import Path

from sqlalchemy import inspect, select, text
from sqlalchemy.dialects.postgresql import insert

from backend.database import SessionLocal, engine
from backend.models import Base, Dish, Restaurant, User
from backend.services.accounts import build_address, create_user

DEMO_PASSWORD = "twiggy-demo-2026"
DEMO_USERS = [
    ("demo.veg@example.com", "veg", ["peanut"], 500, "Bengaluru"),
    ("demo.nonveg@example.com", "nonveg", [], 800, "Mumbai"),
]
DATA_FOLDER = Path(__file__).parent / "data"


def load_rows(file_name: str) -> list[dict]:
    text = (DATA_FOLDER / file_name).read_text(encoding="utf-8")
    return json.loads(text)


def upsert(db, model, rows: list[dict]) -> None:
    """Insert all rows in one statement, or update them when the id already exists."""
    statement = insert(model).values(rows)
    updates = {column: statement.excluded[column] for column in rows[0] if column != "id"}
    db.execute(statement.on_conflict_do_update(index_elements=["id"], set_=updates))


def add_demo_users(db) -> None:
    """Create the logins listed in the README, unless they already exist."""
    for email, diet, allergens, budget, city in DEMO_USERS:
        if db.scalar(select(User.id).where(User.email == email)):
            continue
        profile = {"diet": diet, "allergens": allergens, "budget": budget}
        address = build_address("1 Demo Street", city, None, None)
        create_user(db, email, DEMO_PASSWORD, "Demo User", profile, address)


def change_table(statements: list[str]) -> None:
    """Change a live table, or give up after 5 seconds. Waiting longer would block every order."""
    with engine.begin() as connection:
        connection.execute(text("set local lock_timeout = '5s'"))
        for statement in statements:
            connection.execute(text(statement))


def add_new_columns() -> None:
    """Add columns that were introduced after the live tables were created."""
    new_columns = [
        ("carts", "max_total", "integer"),
        ("carts", "searched_price", "integer"),
        ("users", "avatar", "varchar not null default 'momo'"),
    ]
    tables = inspect(engine)
    for table, name, kind in new_columns:
        existing = {column["name"] for column in tables.get_columns(table)}
        if name not in existing:
            change_table([f"alter table {table} add column {name} {kind}"])


def allow_genie_tokens() -> None:
    """Let older databases store the token type that Genie uses."""
    rules = inspect(engine).get_check_constraints("access_tokens")
    if any(rule["name"] == "kind_known" and "genie" in rule["sqltext"] for rule in rules):
        return
    new_rule = "check (kind in ('session', 'mcp', 'genie'))"
    change_table(
        [
            "alter table access_tokens drop constraint if exists kind_known",
            f"alter table access_tokens add constraint kind_known {new_rule}",
        ]
    )


def seed() -> None:
    """Create missing tables and load the dataset. Safe to run again."""
    Base.metadata.create_all(engine)
    add_new_columns()
    allow_genie_tokens()
    restaurants = load_rows("restaurants.json")
    dishes = load_rows("dishes.json")
    with SessionLocal() as db:
        upsert(db, Restaurant, restaurants)
        upsert(db, Dish, dishes)
        db.commit()
        add_demo_users(db)
    print(f"Seeded {len(restaurants)} restaurants and {len(dishes)} dishes")


if __name__ == "__main__":
    seed()
