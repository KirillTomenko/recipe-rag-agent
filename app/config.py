"""
Конфигурация проекта.
Все чувствительные значения берутся из переменных окружения (.env).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    # --- OpenAI (через ProxyAPI) ---
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    chat_model: str = os.getenv("CHAT_MODEL", "gpt-4o-mini")

    # --- Pinecone ---
    pinecone_api_key: str = os.getenv("PINECONE_API_KEY", "")
    pinecone_index_name: str = os.getenv("PINECONE_INDEX_NAME", "recipe-rag-index")
    pinecone_embedding_dimension: int = int(os.getenv("PINECONE_EMBEDDING_DIMENSION", "1536"))

    # --- Telegram ---
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")

    # --- Karing SOCKS5-прокси (нужен для доступа к Telegram API из РФ) ---
    use_telegram_proxy: bool = _get_bool("USE_TELEGRAM_PROXY", True)
    telegram_proxy_url: str = os.getenv("TELEGRAM_PROXY_URL", "socks5://127.0.0.1:3067")

    # --- Внешнее API рецептов (TheMealDB, без ключа) ---
    recipe_api_base_url: str = os.getenv("RECIPE_API_BASE_URL", "https://www.themealdb.com/api/json/v1/1")

    # --- Локальное хранилище избранного/рейтингов ---
    sqlite_path: str = os.getenv("SQLITE_PATH", "data/favorites.db")

    # --- Чанкинг для RAG ---
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "800"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "120"))


settings = Settings()
