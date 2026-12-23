from sqlalchemy import func, select

from backend.models import Dish, Restaurant
from backend.seed import load_rows, seed


def test_every_dataset_row_is_loaded_unchanged(db):
    for model, file_name in ((Restaurant, "restaurants.json"), (Dish, "dishes.json")):
        stored = {row.id: row for row in db.scalars(select(model))}
        expected_rows = load_rows(file_name)
        assert len(stored) == len(expected_rows)
        for expected in expected_rows:
            actual = {field: getattr(stored[expected["id"]], field) for field in expected}
            assert actual == expected


def test_seeding_twice_adds_nothing(db):
    seed()
    assert db.scalar(select(func.count()).select_from(Dish)) == 3000
    assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
