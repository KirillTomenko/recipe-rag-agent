"""
Парсинг веб-страниц по URL и разбиение текста на чанки для последующей
индексации в векторное хранилище.
"""
from __future__ import annotations

import logging
import re

import requests
from bs4 import BeautifulSoup

from app.config import settings

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class URLProcessingError(Exception):
    """Ошибка при получении или разборе страницы."""


def fetch_and_extract_text(url: str, timeout: int = 15) -> str:
    """Скачивает страницу и извлекает из неё читаемый текст."""
    try:
        response = requests.get(url, headers={"User-Agent": _USER_AGENT}, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Не удалось загрузить URL: %s", url)
        raise URLProcessingError(f"Не удалось загрузить страницу: {exc}") from exc

    soup = BeautifulSoup(response.text, "html.parser")

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    text = re.sub(r"\n{2,}", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())

    if not text:
        raise URLProcessingError("На странице не найдено текстового содержимого")

    return text


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[str]:
    """Разбивает текст на перекрывающиеся чанки по символам.

    Простая, не зависящая от внешних тяжёлых пакетов реализация
    (эквивалент RecursiveCharacterTextSplitter из LangChain, но без
    самой зависимости).
    """
    chunk_size = chunk_size or settings.chunk_size
    chunk_overlap = chunk_overlap or settings.chunk_overlap

    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap должен быть меньше chunk_size")

    paragraphs = [p for p in text.split("\n") if p.strip()]

    # Шаг 1: собираем "сырые" чанки без перекрытия, разбивая длинные абзацы
    # по chunk_size символов.
    raw_chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            raw_chunks.append(current)
            current = ""

    for para in paragraphs:
        candidate = f"{current}\n{para}".strip() if current else para
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        flush()

        if len(para) <= chunk_size:
            current = para
        else:
            for start in range(0, len(para), chunk_size):
                raw_chunks.append(para[start:start + chunk_size])

    flush()

    if not raw_chunks:
        return []

    # Шаг 2: добавляем перекрытие с предыдущим чанком для лучшего контекста
    overlapped: list[str] = [raw_chunks[0]]
    for i in range(1, len(raw_chunks)):
        tail = raw_chunks[i - 1][-chunk_overlap:] if chunk_overlap else ""
        overlapped.append((tail + "\n" + raw_chunks[i]).strip())

    return overlapped
