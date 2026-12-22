import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

USERNAME_MIN_LENGTH: int = 3
USERNAME_MAX_LENGTH: int = 50
PASSWORD_MIN_LENGTH: int = 6
PASSWORD_MAX_LENGTH: int = 128
MESSAGE_MIN_LENGTH: int = 1
MESSAGE_MAX_LENGTH: int = 2000
USERNAME_PATTERN: re.Pattern[str] = re.compile(r"^[A-Za-zА-Яа-яЁё0-9_.\-]+$")


def _strip_and_check_length(value: str, field_title: str, min_length: int, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_title} не может быть пустым или состоять только из пробелов")
    if len(cleaned) < min_length:
        raise ValueError(f"{field_title}: минимальная длина — {min_length} символов")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_title}: максимальная длина — {max_length} символов")
    return cleaned


def _validate_username(value: str) -> str:
    cleaned = _strip_and_check_length(value, "Имя пользователя", USERNAME_MIN_LENGTH, USERNAME_MAX_LENGTH)
    if not USERNAME_PATTERN.fullmatch(cleaned):
        raise ValueError("Имя пользователя может содержать только буквы, цифры и символы _ . -")
    return cleaned


def _validate_password(value: str) -> str:
    if not value.strip():
        raise ValueError("Пароль не может быть пустым или состоять только из пробелов")
    if len(value) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"Пароль: минимальная длина — {PASSWORD_MIN_LENGTH} символов")
    if len(value) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"Пароль: максимальная длина — {PASSWORD_MAX_LENGTH} символов")
    return value


class UserRegister(BaseModel):
    """Данные для регистрации нового пользователя."""

    username: str = Field(..., description="Логин (3–50 символов: буквы, цифры, _ . -)", examples=["ivan_petrov"])
    password: str = Field(..., description="Пароль (6–128 символов)", examples=["secret123"])

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return _validate_username(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_password(value)


class UserLogin(BaseModel):
    """Данные для входа пользователя."""

    username: str = Field(..., description="Логин", examples=["ivan_petrov"])
    password: str = Field(..., description="Пароль", examples=["secret123"])

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return _strip_and_check_length(value, "Имя пользователя", USERNAME_MIN_LENGTH, USERNAME_MAX_LENGTH)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_password(value)


class UserOut(BaseModel):
    """Публичные данные пользователя."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class Token(BaseModel):
    """JWT-токен доступа."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class MessageOut(BaseModel):
    """Сообщение в истории переписки."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    sender: Literal["user", "bot"]
    text: str
    created_at: datetime


class SessionCreateResponse(BaseModel):
    """Результат создания новой сессии чата вместе с приветствием бота."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    greeting: MessageOut


class MessageCreate(BaseModel):
    """Сообщение пользователя для отправки боту."""

    session_id: int = Field(..., gt=0, description="Идентификатор сессии чата", examples=[1])
    text: str = Field(..., description="Текст сообщения (1–2000 символов)", examples=["Пропал интернет, что делать?"])

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _strip_and_check_length(value, "Сообщение", MESSAGE_MIN_LENGTH, MESSAGE_MAX_LENGTH)


class MessagePairOut(BaseModel):
    """Пара сообщений: сообщение пользователя и ответ бота."""

    user_message: MessageOut
    bot_message: MessageOut


class ChatHistoryOut(BaseModel):
    """История переписки в рамках одной сессии."""

    session_id: int
    created_at: datetime
    messages: list[MessageOut]


class ErrorOut(BaseModel):
    """Описание ошибки."""

    detail: str
