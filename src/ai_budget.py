"""Shared, fail-closed API budget: SQLite reservations across bot processes."""
import datetime as dt
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import math
import os
from pathlib import Path
import sqlite3
import statistics
import time

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "ai_usage.sqlite3"
PAUSE_PATH = DB_PATH.with_name("ai_paused.flag")


class BudgetExceeded(Exception):
    """Safe, user-readable refusal; no API call was made."""


@dataclass(frozen=True)
class Limits:
    user_minute: int = 3
    guild_minute: int = 10
    key_minute: int = 10
    daily_requests: int = 100
    daily_tokens: int = 25000
    guild_daily_tokens: int = 15000
    key_daily_tokens: int = 25000
    max_prompt_bytes: int = 12000
    max_output: int = 200
    estimated_daily_usd: Decimal = Decimal("1.00")
    usd_per_million_ceiling: Decimal = Decimal("50")
    hourly_warning_tokens: int = 4000

    @classmethod
    def from_env(cls):
        defaults = cls()
        try:
            values = {}
            for field in cls.__dataclass_fields__:
                default = getattr(defaults, field)
                raw = os.environ.get("AI_" + field.upper()) or str(default)
                value = Decimal(raw) if isinstance(default, Decimal) else int(raw)
                if isinstance(value, Decimal) and not value.is_finite():
                    raise ValueError
                if value < 0 or (field == "usd_per_million_ceiling" and value == 0):
                    raise ValueError
                values[field] = value
            return cls(**values)
        except (ValueError, InvalidOperation):
            raise BudgetExceeded("AI budget settings are invalid. Ask the operator to review them.")

    @property
    def global_tokens(self):
        cost_tokens = int(self.estimated_daily_usd * 1000000 / self.usd_per_million_ceiling)
        return min(self.daily_tokens, cost_tokens)


def utc_day(now):
    return dt.datetime.fromtimestamp(now, dt.timezone.utc).date().isoformat()


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=5)
    con.execute("PRAGMA busy_timeout=5000")
    con.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY, ts REAL, day TEXT, user_id TEXT,
            guild_id TEXT, key_id TEXT, tokens INTEGER
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_requests_day ON requests(day)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_requests_ts ON requests(ts)")
    con.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            day TEXT, scope TEXT, kind TEXT, PRIMARY KEY(day, scope, kind)
        )
    """)
    if os.name != "nt":
        DB_PATH.chmod(0o600)
    return con


def context_ids(context):
    author = getattr(context, "author", None)
    guild = getattr(context, "guild", None)
    return str(getattr(author, "id", "unknown")), str(getattr(guild, "id", "dm"))


def set_paused(paused):
    if paused:
        PAUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PAUSE_PATH.touch(exist_ok=True)
    else:
        PAUSE_PATH.unlink(missing_ok=True)


def reserve(api_key, messages, max_tokens, context=None, limits=None, now=None):
    """Atomically admit one request. Reserve conservatively against all budgets."""
    if PAUSE_PATH.exists():
        raise BudgetExceeded("AI requests are paused by the installation owner.")
    limits = limits or Limits.from_env()
    now = time.time() if now is None else now
    day = utc_day(now)
    user, guild = context_ids(context)
    key_id = hashlib.sha256(api_key.encode()).hexdigest()[:24]
    prompt_bytes = sum(len(str(m.get("content", "")).encode("utf-8")) + 64 for m in messages)
    max_output = min(max_tokens, limits.max_output)
    if prompt_bytes > limits.max_prompt_bytes or max_output <= 0:
        raise BudgetExceeded("This AI request exceeds the configured message or output limit.")
    # UTF-8 bytes plus protocol allowance deliberately over-reserve typical text tokens.
    tokens = prompt_bytes + max_output + 64
    try:
        con = db()
        try:
            con.execute("BEGIN IMMEDIATE")
            for field, key, maximum, label in (
                ("user_id", user, limits.user_minute, "Your one-minute AI request limit"),
                ("guild_id", guild, limits.guild_minute, "This server's one-minute AI request limit"),
                ("key_id", key_id, limits.key_minute, "This API key's one-minute request limit"),
            ):
                count = con.execute(
                    f"SELECT COUNT(*) FROM requests WHERE ts>? AND {field}=?",
                    (now - 60, key),
                ).fetchone()[0]
                if count >= maximum:
                    raise BudgetExceeded(label + " has been reached. Try again shortly.")
            count, total = con.execute(
                "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM requests WHERE day=?", (day,)
            ).fetchone()
            if count >= limits.daily_requests or total + tokens > limits.global_tokens:
                raise BudgetExceeded("The shared daily AI budget is exhausted. It resets at midnight UTC.")
            for field, key, cap, label in (
                ("guild_id", guild, limits.guild_daily_tokens, "This server"),
                ("key_id", key_id, limits.key_daily_tokens, "This API key"),
            ):
                used = con.execute(
                    f"SELECT COALESCE(SUM(tokens),0) FROM requests WHERE day=? AND {field}=?",
                    (day, key),
                ).fetchone()[0]
                if used + tokens > cap:
                    raise BudgetExceeded(label + "'s daily AI token budget is exhausted.")
            row = con.execute(
                "INSERT INTO requests(ts, day, user_id, guild_id, key_id, tokens) VALUES(?,?,?,?,?,?)",
                (now, day, user, guild, key_id, tokens),
            ).lastrowid
            con.execute("DELETE FROM requests WHERE ts<?", (now - 8 * 86400,))
            con.execute("DELETE FROM alerts WHERE day<?", (utc_day(now - 8 * 86400),))
            con.commit()
            return row, max_output
        finally:
            con.close()
    except (sqlite3.Error, OSError) as exc:
        raise BudgetExceeded("AI is temporarily unavailable because the usage limiter could not verify the budget.") from exc


def settle(row_id, actual_tokens):
    """Use reported usage when available; unknown outcomes retain the reservation."""
    if not isinstance(actual_tokens, int) or actual_tokens < 0:
        return
    try:
        with closing(db()) as con, con:
            con.execute("UPDATE requests SET tokens=? WHERE id=?", (actual_tokens, row_id))
    except (sqlite3.Error, OSError):
        # Leave the conservative reservation if reporting fails.
        pass


def totals(guild_id=None, now=None):
    day = utc_day(time.time() if now is None else now)
    with closing(db()) as con, con:
        if guild_id is None:
            return con.execute(
                "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM requests WHERE day=?", (day,)
            ).fetchone()
        return con.execute(
            "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM requests WHERE day=? AND guild_id=?",
            (day, str(guild_id)),
        ).fetchone()


def alert_messages(guild_id, limits=None, now=None):
    """Return one-time alerts for guild owners and the configured account operator."""
    limits = limits or Limits.from_env()
    now = time.time() if now is None else now
    day = utc_day(now)
    messages = []
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        for scope, cap in (("global", limits.global_tokens), (str(guild_id), limits.guild_daily_tokens)):
            if scope == "global":
                sql = "SELECT COALESCE(SUM(tokens),0) FROM requests WHERE day=?"
                args = (day,)
            else:
                sql = "SELECT COALESCE(SUM(tokens),0) FROM requests WHERE day=? AND guild_id=?"
                args = (day, scope)
            used = con.execute(sql, args).fetchone()[0]
            warning = "Shared installation" if scope == "global" else "Your Discord server"
            if cap and used >= math.ceil(cap * 0.8):
                changed = con.execute(
                    "INSERT OR IGNORE INTO alerts VALUES(?,?,?)", (day, scope, "daily80")
                ).rowcount
                if changed:
                    messages.append((scope, f"{warning} reached {used:,}/{cap:,} reserved or reported AI tokens today."))
            # Compare the current hour with the same UTC hour on recent active days.
            start = int(now // 3600) * 3600
            query = "SELECT COALESCE(SUM(tokens),0) FROM requests WHERE ts>=? AND ts<?"
            extra = () if scope == "global" else (scope,)
            if extra:
                query += " AND guild_id=?"
            hourly = con.execute(query, (start, start + 3600, *extra)).fetchone()[0]
            history = [con.execute(
                query, (start - i * 86400, start + 3600 - i * 86400, *extra)
            ).fetchone()[0] for i in range(1, 8)]
            active = [value for value in history if value]
            threshold = max(limits.hourly_warning_tokens, 3 * statistics.median(active)) if len(active) >= 3 else limits.hourly_warning_tokens
            if threshold and hourly >= threshold:
                changed = con.execute(
                    "INSERT OR IGNORE INTO alerts VALUES(?,?,?)", (day, scope, f"burst-{start}")
                ).rowcount
                if changed:
                    messages.append((scope, f"{warning} used {hourly:,} AI tokens this hour, above its warning threshold."))
    return messages
