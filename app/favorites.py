"""
Хранилище избранных блюд и их рейтингов (SQLite).

Расширение функционала по заданию:
- рейтинг избранных блюд (1-5) на пользователя;
- список избранного пользователя;
- общий топ блюд по среднему рейтингу.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    recipe_id TEXT NOT NULL,
    recipe_name TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    video_url TEXT,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, recipe_id)
);
"""


@dataclass
class FavoriteRecord:
    user_id: int
    recipe_id: str
    recipe_name: str
    rating: int
    video_url: str | None
    added_at: str


def _ensure_dir(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def _connect():
    _ensure_dir(settings.sqlite_path)
    conn = sqlite3.connect(settings.sqlite_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _connect():
        pass


def add_or_update_favorite(
    user_id: int,
    recipe_id: str,
    recipe_name: str,
    rating: int,
    video_url: str | None = None,
) -> None:
    if not 1 <= rating <= 5:
        raise ValueError("Рейтинг должен быть от 1 до 5")
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO favorites (user_id, recipe_id, recipe_name, rating, video_url)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, recipe_id)
            DO UPDATE SET rating = excluded.rating, video_url = excluded.video_url
            """,
            (user_id, recipe_id, recipe_name, rating, video_url),
        )


def get_user_favorites(user_id: int) -> list[FavoriteRecord]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM favorites WHERE user_id = ? ORDER BY rating DESC, added_at DESC",
            (user_id,),
        ).fetchall()
    return [
        FavoriteRecord(
            user_id=r["user_id"],
            recipe_id=r["recipe_id"],
            recipe_name=r["recipe_name"],
            rating=r["rating"],
            video_url=r["video_url"],
            added_at=r["added_at"],
        )
        for r in rows
    ]


def get_top_rated(limit: int = 10) -> list[tuple[str, float, int]]:
    """Топ блюд по среднему рейтингу среди всех пользователей.

    Возвращает список (recipe_name, avg_rating, votes_count).
    """
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT recipe_name, AVG(rating) AS avg_rating, COUNT(*) AS votes
            FROM favorites
            GROUP BY recipe_name
            ORDER BY avg_rating DESC, votes DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [(r["recipe_name"], round(r["avg_rating"], 2), r["votes"]) for r in rows]


def remove_favorite(user_id: int, recipe_id: str) -> None:
    with _connect() as conn:
        conn.execute(
            "DELETE FROM favorites WHERE user_id = ? AND recipe_id = ?",
            (user_id, recipe_id),
        )
