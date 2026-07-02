import pytest

from app import favorites


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test_favorites.db"
    monkeypatch.setattr(favorites.settings, "sqlite_path", str(db_path))
    favorites.init_db()
    yield


def test_add_and_get_favorite():
    favorites.add_or_update_favorite(
        user_id=1, recipe_id="52977", recipe_name="Corba", rating=5, video_url="https://youtu.be/x"
    )
    records = favorites.get_user_favorites(1)
    assert len(records) == 1
    assert records[0].recipe_name == "Corba"
    assert records[0].rating == 5


def test_update_existing_favorite_rating():
    favorites.add_or_update_favorite(user_id=1, recipe_id="52977", recipe_name="Corba", rating=3)
    favorites.add_or_update_favorite(user_id=1, recipe_id="52977", recipe_name="Corba", rating=5)
    records = favorites.get_user_favorites(1)
    assert len(records) == 1
    assert records[0].rating == 5


def test_invalid_rating_raises():
    with pytest.raises(ValueError):
        favorites.add_or_update_favorite(user_id=1, recipe_id="1", recipe_name="X", rating=6)


def test_top_rated_orders_by_average():
    favorites.add_or_update_favorite(user_id=1, recipe_id="1", recipe_name="Soup", rating=5)
    favorites.add_or_update_favorite(user_id=2, recipe_id="1", recipe_name="Soup", rating=3)
    favorites.add_or_update_favorite(user_id=1, recipe_id="2", recipe_name="Salad", rating=2)

    top = favorites.get_top_rated()
    names = [t[0] for t in top]
    assert names[0] == "Soup"
    assert names[1] == "Salad"


def test_remove_favorite():
    favorites.add_or_update_favorite(user_id=1, recipe_id="1", recipe_name="Soup", rating=4)
    favorites.remove_favorite(1, "1")
    assert favorites.get_user_favorites(1) == []
