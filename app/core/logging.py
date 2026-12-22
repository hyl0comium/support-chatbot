import logging
import sys

from app.core.config import settings

LOGGER_NAME: str = "support_bot"
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> logging.Logger:
    """Настраивает логгер приложения для записи HTTP-запросов и исключений."""
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger

    logger.setLevel(settings.LOG_LEVEL.upper())
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Возвращает основной логгер приложения или его дочерний логгер."""
    base_logger = setup_logging()
    if name is None:
        return base_logger
    return base_logger.getChild(name)
