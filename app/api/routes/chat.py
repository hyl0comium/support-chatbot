from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.core.logging import get_logger
from app.models.chat import Session as ChatSession
from app.models.schemas import (
    ChatHistoryOut,
    ErrorOut,
    MessageCreate,
    MessageOut,
    MessagePairOut,
    SessionCreateResponse,
)
from app.repositories import chat_repo

logger = get_logger("chat")

router = APIRouter(prefix="/chat", tags=["Чат"])

ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorOut, "description": "Токен отсутствует, некорректен или просрочен"},
    403: {"model": ErrorOut, "description": "Сессия принадлежит другому пользователю"},
    404: {"model": ErrorOut, "description": "Сессия не найдена"},
}


async def _get_owned_session(db: DbSession, session_id: int, user_id: int) -> ChatSession:
    chat_session = await chat_repo.get_session_by_id(db, session_id)
    if chat_session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
    if not chat_repo.is_session_owner(chat_session, user_id):
        logger.warning("Пользователь id=%s пытался получить доступ к чужой сессии id=%s", user_id, session_id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Нет доступа к этой сессии")
    return chat_session


@router.post(
    "/session",
    response_model=SessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать новую сессию чата",
    description=(
        "Создаёт новый диалог с ботом для текущего пользователя. "
        "Бот сразу сохраняет приветственное сообщение со списком тем, с которыми умеет работать."
    ),
    responses={401: ERROR_RESPONSES[401]},
)
async def create_session(db: DbSession, current_user: CurrentUser) -> SessionCreateResponse:
    chat_session, greeting = await chat_repo.create_session(db, current_user.id)
    logger.info("Создана сессия id=%s для пользователя id=%s", chat_session.id, current_user.id)
    return SessionCreateResponse(
        id=chat_session.id,
        created_at=chat_session.created_at,
        greeting=MessageOut.model_validate(greeting),
    )


@router.post(
    "/message",
    response_model=MessagePairOut,
    status_code=status.HTTP_201_CREATED,
    summary="Отправить сообщение боту",
    description=(
        "Сохраняет сообщение пользователя, генерирует ответ бота по ключевым словам "
        "и сохраняет оба сообщения одной транзакцией. Пустые сообщения и сообщения из пробелов отклоняются (422)."
    ),
    responses=ERROR_RESPONSES,
)
async def send_message(payload: MessageCreate, db: DbSession, current_user: CurrentUser) -> MessagePairOut:
    await _get_owned_session(db, payload.session_id, current_user.id)
    user_message, bot_message = await chat_repo.add_message_pair(db, payload.session_id, payload.text)
    return MessagePairOut(
        user_message=MessageOut.model_validate(user_message),
        bot_message=MessageOut.model_validate(bot_message),
    )


@router.get(
    "/history/{session_id}",
    response_model=ChatHistoryOut,
    summary="История переписки",
    description="Возвращает все сообщения указанной сессии в хронологическом порядке. Доступно только владельцу сессии.",
    responses=ERROR_RESPONSES,
)
async def get_history(session_id: int, db: DbSession, current_user: CurrentUser) -> ChatHistoryOut:
    chat_session = await _get_owned_session(db, session_id, current_user.id)
    messages = await chat_repo.get_history(db, session_id)
    return ChatHistoryOut(
        session_id=chat_session.id,
        created_at=chat_session.created_at,
        messages=[MessageOut.model_validate(message) for message in messages],
    )
