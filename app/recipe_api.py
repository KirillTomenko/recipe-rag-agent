"""
Клиент внешнего открытого API рецептов — TheMealDB (https://www.themealdb.com).
Ключ не требуется (используется публичный тестовый ключ "1").

Заменяет собой "заглушку" create_api_request_tool из урока: здесь выполняется
реальный GET-запрос и производится корректный разбор ответа, включая
ссылку на видео-рецепт (YouTube), если она есть у блюда.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import requests

from app.config import settings

logger = logging.getLogger(__name__)


class RecipeAPIError(Exception):
    """Ошибка обращения к внешнему API рецептов."""


@dataclass
class Recipe:
    id: str
    name: str
    category: str | None
    area: str | None
    instructions: str
    thumbnail: str | None
    youtube_url: str | None
    ingredients: list[str] = field(default_factory=list)

    def to_text(self) -> str:
        """Текстовое представление рецепта — удобно для эмбеддинга/чанкинга."""
        lines = [
            f"Название: {self.name}",
            f"Категория: {self.category or '—'}",
            f"Кухня: {self.area or '—'}",
        ]
        if self.ingredients:
            lines.append("Ингредиенты: " + ", ".join(self.ingredients))
        lines.append(f"Инструкция: {self.instructions}")
        if self.youtube_url:
            lines.append(f"Видео-рецепт: {self.youtube_url}")
        return "\n".join(lines)

    def to_telegram_message(self) -> str:
        text = (
            f"🍽 <b>{self.name}</b>\n"
            f"Категория: {self.category or '—'} | Кухня: {self.area or '—'}\n\n"
            f"<b>Ингредиенты:</b>\n" + "\n".join(f"• {i}" for i in self.ingredients) + "\n\n"
            f"<b>Инструкция:</b>\n{self.instructions[:1200]}"
        )
        if self.youtube_url:
            text += f"\n\n🎬 Видео-рецепт: {self.youtube_url}"
        return text


def _parse_meal(raw: dict[str, Any]) -> Recipe:
    ingredients: list[str] = []
    for i in range(1, 21):
        ing = (raw.get(f"strIngredient{i}") or "").strip()
        measure = (raw.get(f"strMeasure{i}") or "").strip()
        if ing:
            ingredients.append(f"{ing} — {measure}" if measure else ing)

    youtube = (raw.get("strYoutube") or "").strip() or None

    return Recipe(
        id=str(raw.get("idMeal")),
        name=raw.get("strMeal", "Без названия"),
        category=raw.get("strCategory"),
        area=raw.get("strArea"),
        instructions=(raw.get("strInstructions") or "").strip(),
        thumbnail=raw.get("strMealThumb"),
        youtube_url=youtube,
        ingredients=ingredients,
    )


def _get(endpoint: str, params: dict[str, Any] | None = None, timeout: int = 15) -> dict[str, Any]:
    url = f"{settings.recipe_api_base_url}/{endpoint}"
    try:
        response = requests.get(url, params=params, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Ошибка запроса к RecipeAPI: %s", url)
        raise RecipeAPIError(f"Не удалось получить данные от API рецептов: {exc}") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise RecipeAPIError("API рецептов вернул некорректный JSON") from exc

    return data


def get_random_recipe() -> Recipe:
    """Реальный GET-запрос: случайный рецепт."""
    data = _get("random.php")
    meals = data.get("meals") or []
    if not meals:
        raise RecipeAPIError("API рецептов не вернул ни одного блюда")
    return _parse_meal(meals[0])


def search_recipes_by_name(name: str) -> list[Recipe]:
    """Реальный GET-запрос: поиск рецептов по названию."""
    data = _get("search.php", params={"s": name})
    meals = data.get("meals") or []
    return [_parse_meal(m) for m in meals]


def get_recipe_by_id(meal_id: str) -> Recipe | None:
    """Реальный GET-запрос: получение рецепта по идентификатору."""
    data = _get("lookup.php", params={"i": meal_id})
    meals = data.get("meals") or []
    if not meals:
        return None
    return _parse_meal(meals[0])
