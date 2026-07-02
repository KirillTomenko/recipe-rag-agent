"""
RAGAgent — класс "умного помощника":

- хранит и ищет знания в векторной базе Pinecone (эмбеддинги через OpenAI /
  ProxyAPI);
- умеет добавлять в базу знаний содержимое произвольных веб-страниц по URL
  (парсинг → чанкинг → эмбеддинг → upsert);
- имеет инструмент (@tool) для реального обращения к внешнему API рецептов
  (TheMealDB), включая видео-рецепты;
- при запуске модулем (`python -m app.rag_agent`) выполняет тестовое
  подключение к Pinecone, чтобы проверить корректность интеграции.
"""
from __future__ import annotations

import logging
import uuid

from langchain_core.tools import tool
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec

from app.config import settings
from app.recipe_api import Recipe, RecipeAPIError, get_random_recipe, search_recipes_by_name
from app.url_processing import chunk_text, fetch_and_extract_text

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


class RAGAgent:
    """RAG-агент с векторной памятью на Pinecone и набором инструментов."""

    def __init__(self) -> None:
        if not settings.openai_api_key:
            logger.warning("OPENAI_API_KEY не задан — вызовы OpenAI/ProxyAPI будут падать")
        if not settings.pinecone_api_key:
            logger.warning("PINECONE_API_KEY не задан — работа с Pinecone будет падать")

        # OpenAI-совместимый клиент через ProxyAPI
        self.openai_client = OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

        # Подключение к Pinecone и создание индекса при отсутствии
        self.pc = Pinecone(api_key=settings.pinecone_api_key)
        self._ensure_index()
        self.index = self.pc.Index(settings.pinecone_index_name)

    # ------------------------------------------------------------------ #
    # Инициализация
    # ------------------------------------------------------------------ #
    def _ensure_index(self) -> None:
        existing = [idx["name"] for idx in self.pc.list_indexes()]
        if settings.pinecone_index_name in existing:
            return

        logger.info("Индекс %s не найден — создаю новый", settings.pinecone_index_name)
        self.pc.create_index(
            name=settings.pinecone_index_name,
            dimension=settings.pinecone_embedding_dimension,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )

    # ------------------------------------------------------------------ #
    # Эмбеддинги
    # ------------------------------------------------------------------ #
    def embed_text(self, text: str) -> list[float]:
        response = self.openai_client.embeddings.create(
            model=settings.embedding_model,
            input=text,
        )
        return response.data[0].embedding

    # ------------------------------------------------------------------ #
    # Запись знаний в векторную БД
    # ------------------------------------------------------------------ #
    def upsert_texts(self, chunks: list[str], source: str, extra_metadata: dict | None = None) -> int:
        """Эмбеддит и сохраняет чанки текста в Pinecone. Возвращает число записей."""
        vectors = []
        for chunk in chunks:
            embedding = self.embed_text(chunk)
            metadata = {"text": chunk, "source": source}
            if extra_metadata:
                metadata.update(extra_metadata)
            vectors.append({"id": str(uuid.uuid4()), "values": embedding, "metadata": metadata})

        if vectors:
            self.index.upsert(vectors=vectors)
        logger.info("В Pinecone сохранено %d чанков из источника: %s", len(vectors), source)
        return len(vectors)

    # ------------------------------------------------------------------ #
    # Обработка URL: парсинг → чанкинг → эмбеддинг → сохранение
    # ------------------------------------------------------------------ #
    def process_url(self, url: str) -> int:
        """Полный пайплайн добавления страницы в базу знаний."""
        text = fetch_and_extract_text(url)
        chunks = chunk_text(text)
        return self.upsert_texts(chunks, source=url)

    def add_recipe_to_knowledge_base(self, recipe: Recipe) -> int:
        """Сохраняет рецепт (в т.ч. с видео-ссылкой) как знание в Pinecone."""
        chunks = chunk_text(recipe.to_text())
        return self.upsert_texts(
            chunks,
            source=f"recipe:{recipe.id}",
            extra_metadata={"recipe_name": recipe.name, "video_url": recipe.youtube_url or ""},
        )

    # ------------------------------------------------------------------ #
    # Поиск и генерация ответа
    # ------------------------------------------------------------------ #
    def search(self, query: str, top_k: int = 4) -> list[dict]:
        query_vector = self.embed_text(query)
        result = self.index.query(vector=query_vector, top_k=top_k, include_metadata=True)
        return [
            {"score": match["score"], "text": match["metadata"].get("text", ""), "source": match["metadata"].get("source", "")}
            for match in result.get("matches", [])
        ]

    def answer(self, query: str, top_k: int = 4) -> str:
        matches = self.search(query, top_k=top_k)
        context = "\n\n".join(f"[{m['source']}]\n{m['text']}" for m in matches) or "Данные не найдены."

        completion = self.openai_client.chat.completions.create(
            model=settings.chat_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Ты кулинарный ассистент. Отвечай на основе предоставленного "
                        "контекста из базы знаний. Если контекста недостаточно — "
                        "честно скажи об этом."
                    ),
                },
                {"role": "user", "content": f"Контекст:\n{context}\n\nВопрос: {query}"},
            ],
        )
        return completion.choices[0].message.content or ""

    # ------------------------------------------------------------------ #
    # Инструменты агента (@tool)
    # ------------------------------------------------------------------ #
    @staticmethod
    @tool
    def get_random_recipe_tool() -> str:
        """Получить случайный рецепт блюда через внешний API (реальный GET-запрос).

        Возвращает текстовое описание рецепта, включая ссылку на видео,
        если она доступна.
        """
        try:
            recipe = get_random_recipe()
        except RecipeAPIError as exc:
            return f"Ошибка получения рецепта: {exc}"
        return recipe.to_text()

    @staticmethod
    @tool
    def search_recipe_tool(name: str) -> str:
        """Найти рецепты по названию блюда через внешний API (реальный GET-запрос).

        Аргумент name — название или часть названия блюда на английском языке.
        """
        try:
            recipes = search_recipes_by_name(name)
        except RecipeAPIError as exc:
            return f"Ошибка поиска рецепта: {exc}"
        if not recipes:
            return "Ничего не найдено."
        return "\n\n---\n\n".join(r.to_text() for r in recipes[:3])

    def get_tools(self) -> list:
        return [self.get_random_recipe_tool, self.search_recipe_tool]


def _test_connection() -> None:
    """Тестовая проверка подключения: базовый вопрос + поиск в Pinecone.

    Ответ по содержанию не важен — важно, что запрос отрабатывает без ошибок,
    подтверждая корректность интеграции с Pinecone и OpenAI/ProxyAPI.
    """
    logger.info("Запуск тестовой проверки RAGAgent...")
    agent = RAGAgent()

    test_query = "Как приготовить простой суп?"
    try:
        matches = agent.search(test_query, top_k=1)
        logger.info("Тестовый поиск в Pinecone выполнен успешно. Найдено совпадений: %d", len(matches))
    except Exception:
        logger.exception("Тестовый поиск в Pinecone завершился ошибкой")
        return

    logger.info("Подключение к Pinecone и OpenAI/ProxyAPI работает корректно ✅")


if __name__ == "__main__":
    _test_connection()
