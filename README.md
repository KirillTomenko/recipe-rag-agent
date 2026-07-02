# 🍳 Recipe RAG Agent — кулинарный RAG-помощник для Telegram

RAG-агент (Retrieval-Augmented Generation), который:

- хранит и ищет знания о рецептах в **векторной базе Pinecone**;
- умеет **добавлять в базу знаний любую веб-страницу по ссылке** — парсинг →
  чанкинг → эмбеддинг → сохранение в Pinecone;
- обращается к **реальному открытому API рецептов** ([TheMealDB](https://www.themealdb.com))
  через инструмент `@tool` — случайный рецепт, поиск по названию, **видео-рецепты**
  (ссылка на YouTube из API);
- реализует **рейтинг избранных блюд** (1–5 ⭐) на пользователя и общий топ блюд
  (SQLite);
- работает как **Telegram-бот** на `aiogram`, с доступом через локальный
  SOCKS5-прокси (Karing) и обращением к OpenAI через **ProxyAPI**.

## Архитектура

```
app/
  config.py          # конфигурация из .env
  rag_agent.py        # класс RAGAgent: Pinecone, эмбеддинги, @tool-инструменты
  recipe_api.py        # клиент TheMealDB (реальные GET-запросы, видео-рецепты)
  url_processing.py    # парсинг URL и чанкинг текста
  favorites.py          # SQLite: избранное и рейтинги блюд
telegram_bot.py          # интерфейс Telegram-бота (aiogram)
main.py                    # тестовая проверка подключения (Pinecone + OpenAI)
tests/                       # pytest-тесты (без сети, на моках)
```

## Установка (Windows, PowerShell, Python 3.12)

Проект рассчитан на **Python 3.12** — более новые версии (3.13/3.14) могут
конфликтовать с `pydantic-core`.

```powershell
# 1. Клонировать репозиторий
git clone https://github.com/KirillTomenko/recipe-rag-agent.git
cd recipe-rag-agent

# 2. Создать виртуальное окружение (используйте python3.12, если несколько версий установлено)
python -m venv venv

# 3. Активировать окружение
.\venv\Scripts\Activate.ps1
# Если PowerShell ругается на политику выполнения скриптов:
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# 4. Установить зависимости
pip install -r requirements.txt

# 5. Настроить переменные окружения
copy .env.example .env
# откройте .env и подставьте свои ключи (см. ниже)
```

## Переменные окружения (`.env`)

| Переменная | Назначение |
|---|---|
| `OPENAI_API_KEY` | Ключ **ProxyAPI** (proxyapi.ru) |
| `OPENAI_BASE_URL` | `https://api.proxyapi.ru/openai/v1` (по умолчанию) |
| `PINECONE_API_KEY` | Ключ Pinecone |
| `PINECONE_INDEX_NAME` | Имя индекса (создаётся автоматически, если не существует) |
| `TELEGRAM_BOT_TOKEN` | Токен бота от @BotFather |
| `USE_TELEGRAM_PROXY` | `true`/`false` — использовать ли SOCKS5-прокси для Telegram |
| `TELEGRAM_PROXY_URL` | `socks5://127.0.0.1:3067` — Karing по умолчанию слушает этот порт |
| `RECIPE_API_BASE_URL` | API рецептов, ключ не требуется |
| `SQLITE_PATH` | Путь к файлу базы избранного |

> **Karing:** запустите Karing и убедитесь, что локальный SOCKS5-прокси
> поднят на порту **3067** (или измените `TELEGRAM_PROXY_URL` под свой порт),
> прежде чем запускать бота — иначе `aiogram` не сможет обратиться к Telegram API.

## Тестовая проверка подключения (Pinecone + OpenAI/ProxyAPI)

Перед запуском бота стоит убедиться, что интеграция настроена верно:

```powershell
python main.py
```

Скрипт создаёт (при необходимости) индекс в Pinecone, выполняет тестовый
поиск по базовому вопросу и печатает в лог `✅`, если всё подключено
корректно. Содержимое ответа при этом не важно — важен сам факт успешного
запроса.

## Запуск Telegram-бота

```powershell
.\venv\Scripts\python.exe .\telegram_bot.py
```

### Команды бота

| Команда | Описание |
|---|---|
| `/start`, `/help` | Приветствие и список команд |
| `/random` | Случайный рецепт (реальный GET к TheMealDB), с видео-рецептом |
| `/find <название>` | Поиск рецепта по названию через внешнее API (например, `/find pasta`) |
| `/add_url <ссылка>` | Добавить страницу в базу знаний: парсинг → чанкинг → эмбеддинг → Pinecone |
| `/search <вопрос>` | RAG-поиск и генерация ответа на основе базы знаний |
| `/favorite` | Оценить последний показанный рецепт (инлайн-кнопки 1–5 ⭐) |
| `/myfavorites` | Список избранных блюд пользователя с рейтингами |
| `/top` | Общий топ блюд по среднему рейтингу среди всех пользователей |

## Тесты

Тесты не требуют сети и реальных ключей — внешние вызовы замоканы:

```powershell
pytest -v
```

## Технологический стек

Python 3.12 · aiogram 3.x · OpenAI SDK (через ProxyAPI) · Pinecone · BeautifulSoup4 ·
SQLite · pytest · aiohttp-socks (Karing SOCKS5-прокси)

## Возможные доработки

- Graph-RAG / Hybrid-RAG поверх Pinecone для более точного поиска;
- вынос избранного/рейтингов в Supabase/Postgres для мультипользовательского масштабирования;
- добавление FastAPI-эндпоинтов поверх `RAGAgent` для интеграции с другими каналами.
