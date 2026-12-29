"""Explicit owner-confirmed campaign reset with a private, atomic archive."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import sqlite3
import time
import uuid

from src.campaign_retention import preserve_reset_finale, prune_scope


def discard_checkpoints(db, guild_id, channel_id=None):
    """After an explicit archive, the archived full save is authoritative."""
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaign_checkpoints'").fetchone()
    if exists:
        if channel_id is None:
            db.execute("DELETE FROM campaign_checkpoints WHERE guild=?", (str(guild_id),))
        else:
            db.execute("DELETE FROM campaign_checkpoints WHERE guild=? AND channel=?", (str(guild_id), str(channel_id)))


def _rows(db, guild_id):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaigns'").fetchone()
    if not exists:
        return []
    return db.execute("SELECT channel, data FROM campaigns WHERE guild=? ORDER BY channel",
                      (str(guild_id),)).fetchall()


def _digest(rows):
    return tuple((str(channel), hashlib.sha256(data.encode("utf-8")).hexdigest()) for channel, data in rows)


def _require_delivered(rows):
    for _, raw in rows:
        if any(not reward.get("delivered") for reward in json.loads(raw).get("reward_outbox", ())):
            raise ValueError("Campaign collectibles are still pending. Resume the campaign to retry delivery first.")


def snapshot_campaigns(path, guild_id, *, hard_reset=False):
    """Preview only: opaque revision/data digests, no private sheet content."""
    path = Path(path)
    if not path.exists():
        return ()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        rows = _rows(db, guild_id)
        if hard_reset:
            _require_delivered(rows)
        return _digest(rows)


def archive_campaigns(path, guild_id, snapshot, *, hard_reset=False):
    """Archive and remove exactly the previewed guild saves in one transaction."""
    path = Path(path)
    snapshot = tuple(snapshot)
    if not path.exists() and not hard_reset:
        if snapshot:
            raise ValueError("Campaign data changed since preview. Nothing reset.")
        return 0
    # A hard reset must persist the Hall suppression marker even when no
    # active save remains (e.g. the last completed ranking is recoverable).
    mode = "rwc" if hard_reset else "rw"
    with closing(sqlite3.connect(path.resolve().as_uri() + f"?mode={mode}", uri=True, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = _rows(db, guild_id)
        if _digest(rows) != snapshot:
            raise ValueError("Campaign data changed since preview. Nothing reset.")
        now = time.time()
        if hard_reset:
            _require_delivered(rows)
            db.execute("""CREATE TABLE IF NOT EXISTS campaign_hall_reset (
                guild TEXT PRIMARY KEY, reset_at REAL NOT NULL)""")
            db.execute("INSERT INTO campaign_hall_reset VALUES (?,?) "
                       "ON CONFLICT(guild) DO UPDATE SET reset_at=excluded.reset_at",
                       (str(guild_id), now))
        if not rows:
            return 0
        db.execute("""
            CREATE TABLE IF NOT EXISTS campaign_reset_archive (
                reset_id TEXT NOT NULL, guild TEXT NOT NULL, channel TEXT NOT NULL,
                archived_at REAL NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY(reset_id, guild, channel)
            )
        """)
        reset_id = uuid.uuid4().hex
        db.executemany("INSERT INTO campaign_reset_archive(reset_id,guild,channel,archived_at,data) VALUES (?,?,?,?,?)",
                       [(reset_id, str(guild_id), str(channel), now, data) for channel, data in rows])
        deleted = db.execute("DELETE FROM campaigns WHERE guild=?", (str(guild_id),)).rowcount
        if deleted != len(rows):
            raise ValueError("Campaign reset could not be verified. Nothing reset.")
        for channel, raw in rows:
            if not hard_reset:
                preserve_reset_finale(db, guild_id, channel, raw, now)
            prune_scope(db, guild_id, channel, "reset")
        return deleted


def _completed_row(db, guild_id, channel_id):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaigns'").fetchone()
    row = db.execute("SELECT channel,data FROM campaigns WHERE guild=? AND channel=?",
                     (str(guild_id), str(channel_id))).fetchone() if exists else None
    if row is None:
        raise ValueError("No saved campaign in the selected channel.")
    from src.campaign import QUESTS
    state = json.loads(row[1])
    if state.get("chapter", -1) < len(QUESTS) or not state.get("ending") or state.get("encounter"):
        raise ValueError("The campaign must be completed before using campaign-only cleanup.")
    if any(not reward.get("delivered") for reward in state.get("reward_outbox", ())):
        raise ValueError("Campaign collectibles are still pending. Resume the completed campaign to retry delivery first.")
    return row


def snapshot_completed_campaign(path, guild_id, channel_id):
    """Read-only, exact hash of the one completed campaign selected by channel."""
    path = Path(path)
    if not path.exists():
        raise ValueError("No saved campaign in the selected channel.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        return _digest([_completed_row(db, guild_id, channel_id)])


def archive_completed_campaign(path, guild_id, channel_id, snapshot):
    """Atomically archive and reset one exact completed campaign; return durable reset ID."""
    path = Path(path)
    if not path.exists():
        raise ValueError("Campaign data changed since preview. Nothing reset.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _completed_row(db, guild_id, channel_id)
        if _digest([row]) != tuple(snapshot):
            raise ValueError("Campaign data changed since preview. Nothing reset.")
        db.execute("""
            CREATE TABLE IF NOT EXISTS campaign_reset_archive (
                reset_id TEXT NOT NULL, guild TEXT NOT NULL, channel TEXT NOT NULL,
                archived_at REAL NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY(reset_id, guild, channel)
            )
        """)
        reset_id = uuid.uuid4().hex
        now = time.time()
        db.execute("INSERT INTO campaign_reset_archive(reset_id,guild,channel,archived_at,data) VALUES (?,?,?,?,?)",
                   (reset_id, str(guild_id), str(channel_id), now, row[1]))
        deleted = db.execute("DELETE FROM campaigns WHERE guild=? AND channel=?",
                             (str(guild_id), str(channel_id))).rowcount
        if deleted != 1:
            raise ValueError("Campaign reset could not be verified. Nothing reset.")
        preserve_reset_finale(db, guild_id, channel_id, row[1], now)
        prune_scope(db, guild_id, channel_id, "reset")
        return reset_id


def hall_reset_at(db, guild_id):
    """Most recent explicit full reset; ordinary rollover never changes this."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaign_hall_reset'").fetchone():
        return None
    row = db.execute("SELECT reset_at FROM campaign_hall_reset WHERE guild=?", (str(guild_id),)).fetchone()
    return row[0] if row else None


def hall_reset_cutoff(path, guild_id):
    path = Path(path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        return hall_reset_at(db, guild_id)


def hall_campaign_allowed(path, guild_id, channel_id, campaign_id):
    """Suppress old in-flight records after hard reset; allow new saves and finales."""
    path = Path(path)
    if not path.exists():
        return True
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        cutoff = hall_reset_at(db, guild_id)
        if cutoff is None:
            return True
        key = (str(guild_id), str(channel_id))
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "campaigns" in names:
            row = db.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?", key).fetchone()
            if row and json.loads(row[0]).get("campaign_id") == campaign_id:
                return True
        if "campaign_completed_archive" in names:
            row = db.execute("SELECT 1 FROM campaign_completed_archive "
                             "WHERE guild=? AND channel=? AND campaign_id=? AND archived_at>?",
                             (*key, campaign_id, cutoff)).fetchone()
            if row:
                return True
        if "campaign_reset_archive" in names:
            # An ordinary reset after the hard reset can still finish draining
            # its already-earned chronicle; the hard reset's own snapshot uses
            # the identical timestamp as the marker and is never eligible.
            rows = db.execute("SELECT data FROM campaign_reset_archive "
                              "WHERE guild=? AND channel=? AND archived_at>?", (*key, cutoff))
            if any(json.loads(raw).get("campaign_id") == campaign_id for (raw,) in rows):
                return True
        return False
