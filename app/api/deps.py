from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_maker
from app.core.logging import get_logger
from app.core.security import TokenError, decode_access_token
from app.models.users import User

logger = get_logger("deps")

bearer_scheme = HTTPBearer(auto_error=False, description="JWT-токен, полученный в POST /auth/login")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Выдаёт асинхронную сессию БД на время обработки запроса."""
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Извлекает Bearer-токен из заголовка Authorization, проверяет его и возвращает пользователя из БД."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("Не передан токен авторизации")

    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        logger.warning("Отклонён токен: %s", exc)
        raise _unauthorized(str(exc)) from exc

    subject = payload.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise _unauthorized("Некорректный токен") from exc

    user = await db.get(User, user_id)
    if user is None:
        raise _unauthorized("Пользователь не найден")
    return user


DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
