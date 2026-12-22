from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, decode_access_token, get_password_hash, verify_password
from app.models.chat import Message
from app.models.users import User
from app.repositories.chat_repo import (
    DEFAULT_REPLY,
    GREETING_TEXT,
    REPLY_BALANCE,
    REPLY_MASTER,
    REPLY_OUTAGE,
    REPLY_ROUTER,
    REPLY_SPEED,
    generate_bot_reply,
)
from tests.conftest import register_and_login

pytestmark = pytest.mark.asyncio


async def create_chat_session(client: AsyncClient, headers: dict[str, str]) -> int:
    response = await client.post("/chat/session", headers=headers)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


# ---------- Аутентификация ----------


async def test_register_and_login(client: AsyncClient, db_session: AsyncSession) -> None:
    response = await client.post("/auth/register", json={"username": "  bob  ", "password": "secret123"})
    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "bob"
    assert "id" in body
    assert "password" not in body and "hashed_password" not in body

    user = (await db_session.execute(select(User).where(User.username == "bob"))).scalar_one()
    assert user.hashed_password != "secret123"
    assert user.hashed_password.startswith("$argon2")

    login_response = await client.post("/auth/login", json={"username": "bob", "password": "secret123"})
    assert login_response.status_code == 200
    token_body = login_response.json()
    assert token_body["token_type"] == "bearer"
    assert decode_access_token(token_body["access_token"])["sub"] == str(body["id"])


async def test_register_duplicate_username(client: AsyncClient) -> None:
    payload = {"username": "bob", "password": "secret123"}
    assert (await client.post("/auth/register", json=payload)).status_code == 201
    response = await client.post("/auth/register", json=payload)
    assert response.status_code == 409


async def test_login_wrong_password(client: AsyncClient) -> None:
    await client.post("/auth/register", json={"username": "bob", "password": "secret123"})
    response = await client.post("/auth/login", json={"username": "bob", "password": "wrong-password"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "   ", "password": "secret123"},
        {"username": "ab", "password": "secret123"},
        {"username": "bob", "password": "123"},
        {"username": "bob", "password": "        "},
        {"username": "bad name!", "password": "secret123"},
    ],
)
async def test_register_validation(client: AsyncClient, payload: dict[str, str]) -> None:
    response = await client.post("/auth/register", json=payload)
    assert response.status_code == 422


# ---------- Сессии и сообщения ----------


async def test_create_session_returns_greeting(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.post("/chat/session", headers=auth_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["greeting"]["sender"] == "bot"
    assert body["greeting"]["text"] == GREETING_TEXT
    for topic in ("Пропал интернет", "Низкая скорость", "Настройка роутера", "Пополнение баланса", "Вызов мастера"):
        assert topic in body["greeting"]["text"]


async def test_send_message_saves_user_and_bot_messages(
    client: AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    session_id = await create_chat_session(client, auth_headers)

    response = await client.post(
        "/chat/message",
        headers=auth_headers,
        json={"session_id": session_id, "text": "   Пропал интернет, что делать?  "},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user_message"]["sender"] == "user"
    assert body["user_message"]["text"] == "Пропал интернет, что делать?"
    assert body["bot_message"]["sender"] == "bot"
    assert body["bot_message"]["text"] == REPLY_OUTAGE

    result = await db_session.execute(
        select(Message).where(Message.session_id == session_id, Message.sender.in_(["user", "bot"])).order_by(Message.id)
    )
    messages = result.scalars().all()
    senders_and_texts = [(message.sender, message.text) for message in messages]
    assert ("user", "Пропал интернет, что делать?") in senders_and_texts
    assert ("bot", REPLY_OUTAGE) in senders_and_texts
    assert [message.sender for message in messages] == ["bot", "user", "bot"]


async def test_get_history(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    session_id = await create_chat_session(client, auth_headers)
    await client.post("/chat/message", headers=auth_headers, json={"session_id": session_id, "text": "Низкая скорость"})
    await client.post("/chat/message", headers=auth_headers, json={"session_id": session_id, "text": "Как пополнить баланс?"})

    response = await client.get(f"/chat/history/{session_id}", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == session_id
    messages = body["messages"]
    assert [message["sender"] for message in messages] == ["bot", "user", "bot", "user", "bot"]
    assert messages[0]["text"] == GREETING_TEXT
    assert messages[1]["text"] == "Низкая скорость"
    assert messages[2]["text"] == REPLY_SPEED
    assert messages[3]["text"] == "Как пополнить баланс?"
    assert messages[4]["text"] == REPLY_BALANCE


@pytest.mark.parametrize("text", ["", "   ", "\n\t  "])
async def test_send_empty_message_rejected(
    client: AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession, text: str
) -> None:
    session_id = await create_chat_session(client, auth_headers)
    response = await client.post("/chat/message", headers=auth_headers, json={"session_id": session_id, "text": text})
    assert response.status_code == 422

    result = await db_session.execute(select(Message).where(Message.session_id == session_id, Message.sender == "user"))
    assert result.scalars().all() == []


async def test_send_too_long_message_rejected(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    session_id = await create_chat_session(client, auth_headers)
    response = await client.post("/chat/message", headers=auth_headers, json={"session_id": session_id, "text": "а" * 2001})
    assert response.status_code == 422


async def test_nonexistent_session_returns_404(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    history_response = await client.get("/chat/history/9999", headers=auth_headers)
    assert history_response.status_code == 404
    message_response = await client.post("/chat/message", headers=auth_headers, json={"session_id": 9999, "text": "Привет"})
    assert message_response.status_code == 404


async def test_foreign_session_access_forbidden(
    client: AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    owner_session_id = await create_chat_session(client, auth_headers)
    intruder_headers = await register_and_login(client, "mallory")

    history_response = await client.get(f"/chat/history/{owner_session_id}", headers=intruder_headers)
    assert history_response.status_code == 403

    message_response = await client.post(
        "/chat/message", headers=intruder_headers, json={"session_id": owner_session_id, "text": "Чужая сессия"}
    )
    assert message_response.status_code == 403

    result = await db_session.execute(select(Message).where(Message.session_id == owner_session_id, Message.sender == "user"))
    assert result.scalars().all() == []


# ---------- JWT ----------


async def test_missing_token_returns_401(client: AsyncClient) -> None:
    response = await client.post("/chat/session")
    assert response.status_code == 401


async def test_invalid_token_returns_401(client: AsyncClient) -> None:
    response = await client.post("/chat/session", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


async def test_expired_token_returns_401(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    login_token = auth_headers["Authorization"].removeprefix("Bearer ")
    user_id = decode_access_token(login_token)["sub"]
    expired_token = create_access_token(subject=user_id, expires_delta=timedelta(minutes=-5))
    response = await client.get("/chat/history/1", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401


async def test_token_for_deleted_user_returns_401(client: AsyncClient) -> None:
    token = create_access_token(subject=424242)
    response = await client.post("/chat/session", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


# ---------- Логика бота и безопасность ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("У меня ПРОПАЛ интернет", REPLY_OUTAGE),
        ("нет интернета с утра", REPLY_OUTAGE),
        ("Очень низкая скорость вечером", REPLY_SPEED),
        ("всё тормозит, видео долго грузится", REPLY_SPEED),
        ("Как настроить роутер?", REPLY_ROUTER),
        ("забыл пароль от wi-fi", REPLY_ROUTER),
        ("Как пополнить баланс?", REPLY_BALANCE),
        ("Где оплатить интернет", REPLY_BALANCE),
        ("Хочу вызвать мастера", REPLY_MASTER),
        ("нужен выезд техника", REPLY_MASTER),
        ("Какая сегодня погода?", DEFAULT_REPLY),
        ("Здравствуйте", GREETING_TEXT),
    ],
)
async def test_generate_bot_reply(text: str, expected: str) -> None:
    assert generate_bot_reply(text) == expected


async def test_default_reply_lists_topics() -> None:
    reply = generate_bot_reply("абракадабра")
    assert "уточните" in reply
    for topic in ("Пропал интернет", "Низкая скорость", "Настройка роутера", "Пополнение баланса", "Вызов мастера"):
        assert topic in reply


async def test_password_hashing() -> None:
    hashed = get_password_hash("secret123")
    assert hashed.startswith("$argon2")
    assert verify_password("secret123", hashed)
    assert not verify_password("other", hashed)


async def test_index_page_served(client: AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    assert "Техподдержка провайдера" in response.text
