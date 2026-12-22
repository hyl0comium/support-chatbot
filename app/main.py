import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import auth, chat
from app.core.config import BASE_DIR, settings
from app.core.logging import get_logger

STATIC_DIR = BASE_DIR / "static"

logger = get_logger()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "Веб-приложение «Чат-бот поддержки» интернет-провайдера. "
        "Бот помогает с темами: пропал интернет, низкая скорость, настройка роутера, "
        "пополнение баланса, вызов мастера."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Логирует каждый HTTP-запрос и перехватывает необработанные исключения."""
    started = time.perf_counter()
    client = request.client.host if request.client else "-"
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.exception("%s %s %s -> 500 (%.1f ms) необработанное исключение", client, request.method, request.url.path, elapsed_ms)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Внутренняя ошибка сервера"},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    log = logger.warning if response.status_code >= 400 else logger.info
    log("%s %s %s -> %s (%.1f ms)", client, request.method, request.url.path, response.status_code, elapsed_ms)
    return response


app.include_router(auth.router)
app.include_router(chat.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["Служебное"], summary="Проверка работоспособности", description="Возвращает статус сервиса.")
async def health() -> dict[str, str]:
    return {"status": "ok"}
