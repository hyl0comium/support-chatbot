import re
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Message
from app.models.chat import Session as ChatSession

SENDER_USER: str = "user"
SENDER_BOT: str = "bot"

TOPICS_LIST: str = (
    "1. Пропал интернет\n"
    "2. Низкая скорость\n"
    "3. Настройка роутера\n"
    "4. Пополнение баланса\n"
    "5. Вызов мастера"
)

GREETING_TEXT: str = (
    "Здравствуйте! Я виртуальный помощник техподдержки интернет-провайдера. "
    "Я могу помочь со следующими вопросами:\n"
    f"{TOPICS_LIST}\n"
    "Опишите, пожалуйста, вашу проблему."
)

DEFAULT_REPLY: str = (
    "Извините, я не совсем понял ваш вопрос. Пожалуйста, уточните проблему — "
    "я умею помогать по следующим темам:\n"
    f"{TOPICS_LIST}\n"
    "Например, напишите: «пропал интернет» или «как пополнить баланс»."
)

REPLY_OUTAGE: str = (
    "Сочувствую, что интернет пропал. Давайте попробуем восстановить связь:\n"
    "1) Проверьте, что роутер включён и индикаторы горят (особенно WAN/Internet).\n"
    "2) Перезагрузите роутер: отключите питание на 30 секунд и включите снова.\n"
    "3) Убедитесь, что сетевой кабель провайдера плотно вставлен в порт WAN.\n"
    "4) Проверьте баланс в личном кабинете — при отрицательном балансе доступ приостанавливается.\n"
    "5) Если интернет не появился через 5 минут, напишите «вызов мастера» — я оформлю заявку."
)

REPLY_SPEED: str = (
    "Низкая скорость обычно связана с Wi-Fi или нагрузкой на сеть. Рекомендую:\n"
    "1) Измерить скорость через кабель на speedtest.net — так исключим влияние Wi-Fi.\n"
    "2) Перезагрузить роутер и закрыть программы, которые качают файлы (торренты, обновления).\n"
    "3) Использовать диапазон 5 ГГц и разместить роутер ближе к устройствам.\n"
    "4) Проверить, что подключено не больше устройств, чем вы ожидаете.\n"
    "Если по кабелю скорость ниже 70% от тарифа, сообщите результаты замера — мы проверим линию."
)

REPLY_ROUTER: str = (
    "Инструкция по настройке роутера:\n"
    "1) Подключитесь к роутеру по кабелю или Wi-Fi (имя сети и пароль указаны на наклейке снизу).\n"
    "2) Откройте в браузере адрес 192.168.0.1 или 192.168.1.1 и войдите (обычно admin / admin).\n"
    "3) В разделе WAN/Интернет выберите тип подключения «Динамический IP (DHCP)».\n"
    "4) В разделе Wi-Fi задайте имя сети и надёжный пароль (WPA2/WPA3, от 8 символов).\n"
    "5) Сохраните настройки и перезагрузите роутер.\n"
    "Если что-то не получается, напишите модель роутера — подскажу точнее."
)

REPLY_BALANCE: str = (
    "Пополнить баланс можно любым удобным способом:\n"
    "1) В личном кабинете на сайте или в мобильном приложении банковской картой без комиссии.\n"
    "2) Через СБП по QR-коду из личного кабинета.\n"
    "3) В терминалах и отделениях банков-партнёров по номеру лицевого счёта.\n"
    "4) Подключив автоплатёж — деньги будут списываться автоматически в день оплаты.\n"
    "Платёж зачисляется в течение нескольких минут, доступ восстанавливается автоматически."
)

REPLY_MASTER: str = (
    "Оформим вызов мастера. Пожалуйста, сообщите:\n"
    "1) Номер договора или лицевого счёта.\n"
    "2) Адрес подключения.\n"
    "3) Контактный телефон и удобное время визита.\n"
    "4) Краткое описание неисправности.\n"
    "Выезд мастера по неисправностям на стороне провайдера бесплатный. "
    "Обычно специалист приезжает в течение 1–2 рабочих дней, перед визитом он вам позвонит."
)

REPLY_HELLO: str = GREETING_TEXT

REPLY_THANKS: str = (
    "Пожалуйста! Рад был помочь. Если появятся другие вопросы — пишите, я всегда на связи."
)

BOT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        REPLY_MASTER,
        (r"мастер", r"техник", r"выезд", r"вызва", r"вызов", r"заявк", r"кабель\s+(повреж|оборван|перебит)"),
    ),
    (
        REPLY_BALANCE,
        (r"баланс", r"пополн", r"оплат", r"плат[её]ж", r"заплат", r"деньг", r"лицев\w*\s+сч[её]т", r"задолженн", r"автоплат"),
    ),
    (
        REPLY_SPEED,
        (r"скорост", r"медленн", r"тормоз", r"лага", r"пинг", r"долго\s+(груз|загруж|открыва)", r"буфериз"),
    ),
    (
        REPLY_ROUTER,
        (r"роутер", r"маршрутизатор", r"wi-?fi", r"вай-?фай", r"пароль\s+от\s+(сети|wi)", r"настро", r"192\.168"),
    ),
    (
        REPLY_OUTAGE,
        (
            r"пропал",
            r"нет\s+(интернета|сети|связи|соединения|подключения)",
            r"не\s+работает",
            r"отключил",
            r"не\s+подключа",
            r"нет\s+доступа",
            r"оборвал",
            r"не\s+грузит",
        ),
    ),
    (
        REPLY_THANKS,
        (r"спасибо", r"благодар"),
    ),
    (
        REPLY_HELLO,
        (r"^\s*(привет|здравствуй|здравствуйте|добрый\s+(день|вечер|утро)|доброе\s+утро|hello|hi)\b",),
    ),
)


def generate_bot_reply(user_text: str) -> str:
    """Анализирует текст пользователя по ключевым словам и шаблонам и возвращает ответ техподдержки."""
    normalized = " ".join(user_text.lower().replace("ё", "е").split())
    for reply, patterns in BOT_RULES:
        for pattern in patterns:
            if re.search(pattern.replace("ё", "е"), normalized):
                return reply
    return DEFAULT_REPLY


async def create_session(db: AsyncSession, user_id: int) -> tuple[ChatSession, Message]:
    """Создаёт новую сессию чата и сохраняет приветственное сообщение бота."""
    chat_session = ChatSession(user_id=user_id)
    db.add(chat_session)
    await db.flush()
    greeting = Message(session_id=chat_session.id, sender=SENDER_BOT, text=GREETING_TEXT)
    db.add(greeting)
    await db.commit()
    await db.refresh(chat_session)
    await db.refresh(greeting)
    return chat_session, greeting


async def get_session_by_id(db: AsyncSession, session_id: int) -> ChatSession | None:
    """Возвращает сессию по идентификатору или None."""
    result = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    return result.scalar_one_or_none()


def is_session_owner(chat_session: ChatSession, user_id: int) -> bool:
    """Проверяет, принадлежит ли сессия указанному пользователю."""
    return chat_session.user_id == user_id


async def get_history(db: AsyncSession, session_id: int) -> Sequence[Message]:
    """Возвращает все сообщения сессии в хронологическом порядке."""
    result = await db.execute(
        select(Message).where(Message.session_id == session_id).order_by(Message.created_at, Message.id)
    )
    return result.scalars().all()


async def add_message_pair(db: AsyncSession, session_id: int, user_text: str) -> tuple[Message, Message]:
    """Сохраняет сообщение пользователя и ответ бота одной транзакцией."""
    user_message = Message(session_id=session_id, sender=SENDER_USER, text=user_text)
    bot_text = generate_bot_reply(user_text)
    bot_message = Message(session_id=session_id, sender=SENDER_BOT, text=bot_text)
    db.add_all([user_message, bot_message])
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(bot_message)
    return user_message, bot_message
