"""
Точка входа проекта.

Запуск без аргументов — тестовая проверка подключения RAG-агента к Pinecone
и OpenAI/ProxyAPI (без запуска Telegram-бота).

Запуск бота: python telegram_bot.py
"""
from app.rag_agent import _test_connection

if __name__ == "__main__":
    _test_connection()
