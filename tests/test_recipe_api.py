from unittest.mock import patch

import pytest

from app.recipe_api import RecipeAPIError, _parse_meal, get_random_recipe, search_recipes_by_name

RAW_MEAL = {
    "idMeal": "52977",
    "strMeal": "Corba",
    "strCategory": "Vegetarian",
    "strArea": "Turkish",
    "strInstructions": "Boil the lentils...",
    "strMealThumb": "https://example.com/corba.jpg",
    "strYoutube": "https://www.youtube.com/watch?v=example",
    "strIngredient1": "Lentils",
    "strMeasure1": "1 cup",
    "strIngredient2": "",
    "strMeasure2": "",
}


def test_parse_meal_extracts_fields_and_ingredients():
    recipe = _parse_meal(RAW_MEAL)
    assert recipe.name == "Corba"
    assert recipe.youtube_url == "https://www.youtube.com/watch?v=example"
    assert recipe.ingredients == ["Lentils — 1 cup"]


def test_parse_meal_handles_missing_youtube():
    raw = dict(RAW_MEAL)
    raw["strYoutube"] = ""
    recipe = _parse_meal(raw)
    assert recipe.youtube_url is None


@patch("app.recipe_api._get")
def test_get_random_recipe_success(mock_get):
    mock_get.return_value = {"meals": [RAW_MEAL]}
    recipe = get_random_recipe()
    assert recipe.name == "Corba"


@patch("app.recipe_api._get")
def test_get_random_recipe_empty_raises(mock_get):
    mock_get.return_value = {"meals": None}
    with pytest.raises(RecipeAPIError):
        get_random_recipe()


@patch("app.recipe_api._get")
def test_search_recipes_by_name(mock_get):
    mock_get.return_value = {"meals": [RAW_MEAL, RAW_MEAL]}
    recipes = search_recipes_by_name("corba")
    assert len(recipes) == 2
