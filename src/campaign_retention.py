"""Bound recovery data without losing lifecycle identities or public finale rankings."""
import json

# Table and identity column names are fixed application constants.
ARCHIVES = {
    "reset": ("campaign_reset_archive", "reset_id"),
    "completed": ("campaign_completed_archive", "campaign_id"),
}
AUDIT_LIMIT = 100


def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def finale_summary(raw):
    """Keep only the fields consumed by the Hall's ranking renderer."""
    try:
        state = json.loads(raw)
        return json.dumps({
            **{key: state[key] for key in (
                "campaign_id", "chapter", "difficulty", "length", "wins", "losses"
            )},
            "chapter_contributors": state.get("chapter_contributors", {}),
            "players": {member: {key: player[key] for key in (
                "class", "xp", "level", "credits", "active", "paused"
            ) if key in player} for member, player in state["players"].items()},
        }, separators=(",", ":"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return "{}"


def preserve_reset_finale(db, guild, channel, raw, archived_at):
    """Keep the compact finale if a completed save is reset rather than rolled over."""
    from src.campaign import QUESTS
    state = json.loads(raw)
    if not state.get("campaign_id") or state.get("chapter", 0) < len(QUESTS) or not state.get("ending"):
        return
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_completed_archive (
        campaign_id TEXT NOT NULL, guild TEXT NOT NULL, channel TEXT NOT NULL,
        archived_at REAL NOT NULL, data TEXT NOT NULL, PRIMARY KEY(campaign_id,guild,channel))""")
    # Equal timestamp makes the reset the authoritative welcome generation.
    db.execute("INSERT OR REPLACE INTO campaign_completed_archive VALUES(?,?,?,?,?)",
               (state["campaign_id"], str(guild), str(channel), archived_at, finale_summary(raw)))


def prune_scope(db, guild, channel, newest=None):
    """One full snapshot plus tiny lifecycle markers, in the caller's transaction.

    The latest completed ranking can still be delivered after the full backup
    is superseded. A reset marker is retained for welcome-card recovery.
    """
    scope = (str(guild), str(channel))
    existing = tables(db)
    latest = {}
    for kind, (table, col) in ARCHIVES.items():
        if table not in existing:
            continue
        row = db.execute(f"SELECT {col},archived_at,data FROM {table} WHERE guild=? AND channel=? "
                         f"ORDER BY archived_at DESC,{col} DESC LIMIT 1", scope).fetchone()
        if row:
            latest[kind] = row
            db.execute(f"DELETE FROM {table} WHERE guild=? AND channel=? AND {col}<>?", (*scope, row[0]))
    checkpoint = None
    if "campaign_checkpoints" in existing:
        checkpoint = db.execute(
            "SELECT campaign_id,revision FROM campaign_checkpoints WHERE guild=? AND channel=? "
            "ORDER BY rowid DESC LIMIT 1", scope
        ).fetchone()
    if newest is None:
        newest = "checkpoint" if checkpoint else max(latest, key=lambda key: latest[key][1], default=None)
    if checkpoint:
        if newest == "checkpoint":
            db.execute("DELETE FROM campaign_checkpoints WHERE guild=? AND channel=? "
                       "AND NOT (campaign_id=? AND revision=?)", (*scope, *checkpoint))
        else:
            db.execute("DELETE FROM campaign_checkpoints WHERE guild=? AND channel=?", scope)
    for kind, row in latest.items():
        if kind == newest:
            continue
        table, col = ARCHIVES[kind]
        compact = finale_summary(row[2]) if kind == "completed" else "{}"
        if compact != row[2]:
            db.execute(f"UPDATE {table} SET data=? WHERE guild=? AND channel=? AND {col}=?",
                       (compact, *scope, row[0]))
    prune_audit(db, *scope, existing=existing)


def prune_audit(db, guild, channel, existing=None):
    if "campaign_test_audit" not in (existing if existing is not None else tables(db)):
        return
    scope = (str(guild), str(channel))
    db.execute("DELETE FROM campaign_test_audit WHERE guild=? AND channel=? AND rowid NOT IN "
               "(SELECT rowid FROM campaign_test_audit WHERE guild=? AND channel=? ORDER BY rowid DESC LIMIT ?)",
               (*scope, *scope, AUDIT_LIMIT))


def migrate_retention(db):
    """One-time migration of old five-checkpoint/unbounded archive versions."""
    if "campaign_retention_v1" in tables(db):
        return
    db.execute("BEGIN IMMEDIATE")
    if "campaign_retention_v1" in tables(db):
        db.commit()
        return
    try:
        scopes = set()
        existing = tables(db)
        for table in ("campaign_checkpoints", "campaign_reset_archive", "campaign_completed_archive", "campaign_test_audit"):
            if table in existing:
                scopes.update(db.execute(f"SELECT DISTINCT guild,channel FROM {table}"))
        for guild, channel in scopes:
            prune_scope(db, guild, channel)
        db.execute("CREATE TABLE campaign_retention_v1 (version INTEGER NOT NULL)")
        db.execute("INSERT INTO campaign_retention_v1 VALUES (1)")
        db.commit()
    except BaseException:
        db.rollback()
        raise
