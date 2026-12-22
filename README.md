# Чат-бот поддержки интернет-провайдера

Итоговый учебный проект по курсу «Разработка программных модулей. Продвинутый Python».
Веб-приложение с регистрацией/входом по JWT и чатом с ботом техподдержки, который помогает по темам:

1. Пропал интернет
2. Низкая скорость
3. Настройка роутера
4. Пополнение баланса
5. Вызов мастера

## Стек

- Python 3.11+, FastAPI, Uvicorn
- SQLAlchemy 2.0 (async, `AsyncSession`) + SQLite (`aiosqlite`)
- Alembic (асинхронные миграции)
- Pydantic v2, pydantic-settings
- Argon2 (`pwdlib[argon2]`) для хэширования паролей
- JWT (`PyJWT`, HS256)
- pytest, pytest-asyncio, httpx (`AsyncClient`)
- Стандартный модуль `logging`

## Структура

```
project/
├── app/
│   ├── main.py                 # FastAPI, CORS, middleware логирования, роутеры, статика, index.html на /
│   ├── api/
│   │   ├── deps.py             # get_db, get_current_user (Bearer JWT)
│   │   └── routes/
│   │       ├── auth.py         # POST /auth/register, POST /auth/login
│   │       └── chat.py         # POST /chat/session, POST /chat/message, GET /chat/history/{session_id}
│   ├── core/
│   │   ├── config.py           # SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, DATABASE_URL
│   │   ├── database.py         # AsyncEngine, async_sessionmaker, Base
│   │   ├── logging.py          # настройка логгера
│   │   └── security.py         # Argon2 + JWT
│   ├── models/
│   │   ├── users.py            # User
│   │   ├── chat.py             # Session, Message
│   │   └── schemas.py          # Pydantic-схемы
│   └── repositories/
│       └── chat_repo.py        # работа с БД, add_message_pair, generate_bot_reply
├── static/                     # index.html, style.css, api.js, script.js
├── tests/                      # conftest.py, test_chat.py
├── alembic/                    # env.py, script.py.mako, versions/0001_initial.py
├── alembic.ini
├── requirements.txt
└── README.md
```

## Установка

```bash
cd project
python3.11 -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows (PowerShell)
# .venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install -r requirements.txt
```

### Настройки (необязательно)

Все настройки имеют значения по умолчанию и могут быть переопределены переменными окружения
или файлом `.env` в корне проекта:

```env
SECRET_KEY=замените-на-длинную-случайную-строку
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
DATABASE_URL=sqlite+aiosqlite:///./chatbot.db
LOG_LEVEL=INFO
```

Сгенерировать секрет: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

По умолчанию база создаётся в файле `chatbot.db` в корне проекта.

## Миграции Alembic

```bash
alembic upgrade head          # создать/обновить таблицы users, sessions, messages
alembic current               # текущая ревизия
alembic downgrade base        # откатить все миграции
alembic revision --autogenerate -m "описание"   # новая миграция после изменения моделей
```

`alembic/env.py` берёт `DATABASE_URL` из `app.core.config.settings` и выполняет миграции через асинхронный движок.

## Запуск сервера

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Веб-интерфейс: http://127.0.0.1:8000/
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

Каждый HTTP-запрос записывается в лог (метод, путь, статус, время обработки), необработанные исключения логируются со стеком и возвращаются клиенту как `500`.

## Тесты

```bash
pytest -v
```

Тесты используют отдельную in-memory базу SQLite для каждого теста (зависимость `get_db` переопределяется),
поэтому миграции и запущенный сервер для них не нужны. Покрыто:

- регистрация, вход, дубликат логина, неверный пароль, валидация полей;
- создание сессии с приветствием бота;
- отправка сообщения с проверкой, что в БД сохранены оба сообщения (`user` и `bot`);
- получение истории переписки;
- запрет доступа к чужой сессии (`403`) и несуществующая сессия (`404`);
- пустые сообщения / сообщения из пробелов и слишком длинные сообщения (`422`);
- отсутствующий, некорректный и просроченный JWT (`401`);
- логика `generate_bot_reply` для всех 5 тем и ответа по умолчанию.

## Логика API и коды ответов

| Ситуация | Код |
|---|---|
| Успешная регистрация / создание сессии / отправка сообщения | `201` |
| Успешный вход / получение истории | `200` |
| Ошибка валидации (пустая строка, строка из пробелов, длина) | `422` |
| Нет токена, токен некорректен или просрочен, неверный пароль | `401` |
| Сессия принадлежит другому пользователю | `403` |
| Сессия не найдена | `404` |
| Логин уже занят | `409` |

Выбрана единая логика: чужая сессия — **403 Forbidden**, несуществующая — **404 Not Found**.

При создании сессии бот сразу сохраняет в неё приветственное сообщение со списком тем,
поэтому история новой сессии начинается с сообщения бота.

## Примеры запросов (curl)

Регистрация:

```bash
curl -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "ivan_petrov", "password": "secret123"}'
```

```json
{"id": 1, "username": "ivan_petrov"}
```

Вход:

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "ivan_petrov", "password": "secret123"}'
```

```json
{"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "token_type": "bearer"}
```

Сохраните токен в переменную:

```bash
TOKEN="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

Создание сессии:

```bash
curl -X POST http://127.0.0.1:8000/chat/session \
  -H "Authorization: Bearer $TOKEN"
```

```json
{
  "id": 1,
  "created_at": "2026-12-22T10:00:00",
  "greeting": {
    "id": 1,
    "session_id": 1,
    "sender": "bot",
    "text": "Здравствуйте! Я виртуальный помощник техподдержки интернет-провайдера. ...",
    "created_at": "2026-12-22T10:00:00"
  }
}
```

Отправка сообщения:

```bash
curl -X POST http://127.0.0.1:8000/chat/message \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"session_id": 1, "text": "Пропал интернет"}'
```

```json
{
  "user_message": {"id": 2, "session_id": 1, "sender": "user", "text": "Пропал интернет", "created_at": "..."},
  "bot_message":  {"id": 3, "session_id": 1, "sender": "bot",  "text": "Сочувствую, что интернет пропал. ...", "created_at": "..."}
}
```

История:

```bash
curl http://127.0.0.1:8000/chat/history/1 \
  -H "Authorization: Bearer $TOKEN"
```

Пустое сообщение (ожидается `422`):

```bash
curl -X POST http://127.0.0.1:8000/chat/message \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"session_id": 1, "text": "   "}'
```

## Как бот выбирает ответ

`generate_bot_reply(user_text)` в `app/repositories/chat_repo.py` приводит текст к нижнему регистру,
заменяет «ё» на «е», нормализует пробелы и последовательно проверяет регулярные шаблоны по темам
(вызов мастера → баланс → скорость → роутер → пропал интернет). Также распознаются приветствие и благодарность.
Если совпадений нет, бот вежливо просит уточнить проблему и повторяет список тем.
