"""Server-specific rotating audit logs."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path("logs")


def guild_log_path(guild_id: int) -> Path:
    return LOG_DIR / f"activity-{int(guild_id)}.log"


def log_action(action: str, guild_id: int) -> None:
    LOG_DIR.mkdir(exist_ok=True)
    logger = logging.getLogger(f"activity.{int(guild_id)}")
    if not logger.handlers:
        handler = RotatingFileHandler(guild_log_path(guild_id), maxBytes=1024 * 1024, backupCount=3)
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    logger.info(action)
