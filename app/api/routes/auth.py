from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DbSession
from app.core.logging import get_logger
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.schemas import ErrorOut, Token, UserLogin, UserOut, UserRegister
from app.models.users import User

logger = get_logger("auth")

router = APIRouter(prefix="/auth", tags=["Аутентификация"])


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация пользователя",
    description=(
        "Создаёт нового пользователя. Пароль хранится в виде Argon2-хэша. "
        "Имя пользователя должно быть уникальным: при повторной регистрации возвращается 409 Conflict."
    ),
    responses={409: {"model": ErrorOut, "description": "Пользователь уже существует"}},
)
async def register(payload: UserRegister, db: DbSession) -> User:
    existing = await db.execute(select(User).where(User.username == payload.username))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Пользователь с таким именем уже существует")

    user = User(username=payload.username, hashed_password=get_password_hash(payload.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Пользователь с таким именем уже существует") from exc
    await db.refresh(user)
    logger.info("Зарегистрирован пользователь id=%s username=%s", user.id, user.username)
    return user


@router.post(
    "/login",
    response_model=Token,
    summary="Вход в систему",
    description=(
        "Проверяет логин и пароль и возвращает JWT-токен (HS256). "
        "Токен передаётся в заголовке `Authorization: Bearer <token>` во все эндпоинты чата."
    ),
    responses={401: {"model": ErrorOut, "description": "Неверный логин или пароль"}},
)
async def login(payload: UserLogin, db: DbSession) -> Token:
    result = await db.execute(select(User).where(User.username == payload.username))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        logger.warning("Неудачная попытка входа: username=%s", payload.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверное имя пользователя или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=user.id, extra_claims={"username": user.username})
    logger.info("Пользователь id=%s вошёл в систему", user.id)
    return Token(access_token=token)
