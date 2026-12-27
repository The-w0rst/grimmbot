"""Server-specific rotating audit logs."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path("logs")
logger = logging.getLogger(__name__)


class AuditFileHandler(RotatingFileHandler):
    def handleError(self, record):
        # Let the caller know the audit record wasn't written. Don't print its contents.
        raise OSError("Audit file write failed") from None


def guild_log_path(guild_id: int) -> Path:
    return LOG_DIR / f"activity-{int(guild_id)}.log"


def log_action(action: str, guild_id: int) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    audit = logging.getLogger(f"activity.{int(guild_id)}")
    if not audit.handlers:
        handler = AuditFileHandler(guild_log_path(guild_id), maxBytes=1024 * 1024, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        audit.addHandler(handler)
        audit.setLevel(logging.INFO)
        audit.propagate = False
    audit.info(action)


def audit_action(event, guild_id, *, actor_id, target_id=None, role_id=None,
                 channel_id=None, message_id=None, warning_id=None, count=None, seconds=None):
    """Write action and numeric IDs only, never names, message contents or reasons."""
    if not event.isidentifier():
        raise ValueError("Use a fixed audit event name.")
    fields = {
        "actor": actor_id, "target": target_id, "role": role_id,
        "channel": channel_id, "message": message_id, "warning": warning_id, "count": count, "seconds": seconds,
    }
    entry = " ".join([event, *(f"{key}={int(value)}" for key, value in fields.items() if value is not None)])
    try:
        log_action(entry, guild_id)
    except OSError:
        logger.warning("Could not write %s audit record for guild %s", event, int(guild_id))
        return False
    return True


def audit_note(success):
    return "" if success else " The action succeeded, but the local audit log could not be written."
