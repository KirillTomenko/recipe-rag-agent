"""
Telegram-бот — интерфейс к RAGAgent.

Команды:
  /start, /help      — приветствие и список команд
  /random             — случайный рецепт (реальный GET к TheMealDB), с видео
  /find <название>    — поиск рецептов по названию через внешний API
  /add_url <ссылка>   — добавить страницу в базу знаний (парсинг → чанкинг → эмбеддинг → Pinecone)
  /search <вопрос>     — задать вопрос базе знаний (RAG-поиск + генерация ответа)
  /favorite            — оценить последний показанный рецепт (рейтинг 1-5, инлайн-кнопки)
  /myfavorites         — список избранных блюд пользователя
  /top                 — общий топ блюд по среднему рейтингу

Доступ к Telegram API из РФ — через локальный SOCKS5-прокси Karing
(порт 3067 по умолчанию, см. .env: TELEGRAM_PROXY_URL).
"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app import favorites
from app.config import settings
from app.rag_agent import RAGAgent
from app.recipe_api import Recipe, RecipeAPIError, get_random_recipe, search_recipes_by_name
from app.url_processing import URLProcessingError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# Последний показанный пользователю рецепт (для команды /favorite)
_last_shown_recipe: dict[int, Recipe] = {}

agent = RAGAgent()


def _build_bot() -> Bot:
    """Создаёт Bot с сессией через Karing SOCKS5-прокси, если он включён."""
    if settings.use_telegram_proxy:
        session = AiohttpSession(proxy=settings.telegram_proxy_url)
        logger.info("Telegram-сессия настроена через прокси Karing: %s", settings.telegram_proxy_url)
        return Bot(token=settings.telegram_bot_token, session=session)
    return Bot(token=settings.telegram_bot_token)


bot = _build_bot()
dp = Dispatcher()

HELP_TEXT = (
    "🍳 <b>Кулинарный RAG-помощник</b>\n\n"
    "/random — случайный рецепт с видео\n"
    "/find <название блюда> — поиск рецепта во внешнем API\n"
    "/add_url <ссылка> — добавить страницу в базу знаний\n"
    "/search <вопрос> — спросить базу знаний (RAG)\n"
    "/favorite — оценить последний показанный рецепт\n"
    "/myfavorites — мои избранные блюда\n"
    "/top — топ блюд по рейтингу"
)


def _rating_keyboard(recipe_id: str) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text="⭐" * i, callback_data=f"rate:{recipe_id}:{i}")
        for i in range(1, 6)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


@dp.message(Command("start", "help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@dp.message(Command("random"))
async def cmd_random(message: Message) -> None:
    try:
        recipe = get_random_recipe()
    except RecipeAPIError as exc:
        await message.answer(f"⚠️ {exc}")
        return

    _last_shown_recipe[message.from_user.id] = recipe
    await message.answer(recipe.to_telegram_message(), reply_markup=_rating_keyboard(recipe.id))


@dp.message(Command("find"))
async def cmd_find(message: Message, command: CommandObject) -> None:
    if not command.args:
        await message.answer("Использование: /find <название блюда>, например /find pasta")
        return

    try:
        recipes = search_recipes_by_name(command.args.strip())
    except RecipeAPIError as exc:
        await message.answer(f"⚠️ {exc}")
        return

    if not recipes:
        await message.answer("Ничего не найдено 🤷")
        return

    recipe = recipes[0]
    _last_shown_recipe[message.from_user.id] = recipe
    await message.answer(recipe.to_telegram_message(), reply_markup=_rating_keyboard(recipe.id))


@dp.message(Command("add_url"))
async def cmd_add_url(message: Message, command: CommandObject) -> None:
    if not command.args:
        await message.answer("Использование: /add_url <ссылка>")
        return

    url = command.args.strip()
    await message.answer("⏳ Обрабатываю страницу и добавляю в базу знаний...")
    try:
        count = await asyncio.to_thread(agent.process_url, url)
    except URLProcessingError as exc:
        await message.answer(f"⚠️ {exc}")
        return
    except Exception:
        logger.exception("Ошибка добавления URL в базу знаний")
        await message.answer("⚠️ Не удалось обработать страницу. Проверьте ссылку и попробуйте снова.")
        return

    await message.answer(f"✅ Добавлено {count} фрагментов из страницы в базу знаний.")


@dp.message(Command("search"))
async def cmd_search(message: Message, command: CommandObject) -> None:
    if not command.args:
        await message.answer("Использование: /search <вопрос>")
        return

    await message.answer("🔎 Ищу в базе знаний...")
    try:
        answer = await asyncio.to_thread(agent.answer, command.args.strip())
    except Exception:
        logger.exception("Ошибка RAG-поиска")
        await message.answer("⚠️ Не удалось выполнить поиск. Попробуйте позже.")
        return

    await message.answer(answer or "Не удалось сформировать ответ.")


@dp.message(Command("favorite"))
async def cmd_favorite(message: Message) -> None:
    recipe = _last_shown_recipe.get(message.from_user.id)
    if not recipe:
        await message.answer("Сначала посмотрите рецепт через /random или /find.")
        return
    await message.answer(
        f"Оцените блюдо «{recipe.name}»:",
        reply_markup=_rating_keyboard(recipe.id),
    )


@dp.callback_query(F.data.startswith("rate:"))
async def on_rate(callback: CallbackQuery) -> None:
    _, recipe_id, rating_str = callback.data.split(":")
    rating = int(rating_str)
    user_id = callback.from_user.id

    recipe = _last_shown_recipe.get(user_id)
    if not recipe or recipe.id != recipe_id:
        # Пользователь мог перезапустить бота — восстановим по id, если это возможно,
        # иначе используем то, что знаем.
        recipe_name = recipe.name if recipe else recipe_id
        video_url = recipe.youtube_url if recipe else None
    else:
        recipe_name = recipe.name
        video_url = recipe.youtube_url

    favorites.add_or_update_favorite(
        user_id=user_id,
        recipe_id=recipe_id,
        recipe_name=recipe_name,
        rating=rating,
        video_url=video_url,
    )

    # Заодно сохраняем рецепт в векторную базу знаний, если он был под рукой
    if recipe:
        await asyncio.to_thread(agent.add_recipe_to_knowledge_base, recipe)

    await callback.answer(f"Сохранено: {rating} ⭐")
    await callback.message.answer(f"✅ «{recipe_name}» добавлено в избранное с рейтингом {rating}⭐")


@dp.message(Command("myfavorites"))
async def cmd_myfavorites(message: Message) -> None:
    records = favorites.get_user_favorites(message.from_user.id)
    if not records:
        await message.answer("У вас пока нет избранных блюд. Поставьте оценку через /favorite.")
        return

    lines = ["⭐ <b>Ваши избранные блюда:</b>"]
    for r in records:
        line = f"{r.recipe_name} — {r.rating}⭐"
        if r.video_url:
            line += f" (🎬 {r.video_url})"
        lines.append(line)

    await message.answer("\n".join(lines))


@dp.message(Command("top"))
async def cmd_top(message: Message) -> None:
    top = favorites.get_top_rated()
    if not top:
        await message.answer("Пока никто не оценил ни одного блюда.")
        return

    lines = ["🏆 <b>Топ блюд по рейтингу:</b>"]
    for name, avg_rating, votes in top:
        lines.append(f"{name} — {avg_rating}⭐ ({votes} оценок)")

    await message.answer("\n".join(lines))


async def main() -> None:
    favorites.init_db()
    logger.info("Бот запущен, старт polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
