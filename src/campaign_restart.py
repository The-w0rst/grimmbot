"""Explicit completed-campaign rollover; never deletes Discord messages."""
from contextlib import closing
import json
import time

from src.campaign import CampaignError, _new, _start_settings, _upgrade, quest, describe, pending_champion_members
from src.campaign_retention import prune_scope


def start_new_campaign(store, guild, channel, expected_campaign, difficulty, length):
    """Archive only the completed save and atomically initialize a new one."""
    if not expected_campaign:
        raise CampaignError("No completed campaign. Start with ?cyberstart.")
    with closing(store._connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                         (str(guild), str(channel))).fetchone()
        if row is None:
            raise CampaignError("No completed campaign. Start with ?cyberstart.")
        previous = _upgrade(json.loads(row[0]))
        if previous["campaign_id"] != expected_campaign or quest(previous) is not None or previous["encounter"]:
            raise CampaignError("The campaign has changed or is still underway. Nothing reset.")
        if any(not item["delivered"] for item in previous.get("reward_outbox", [])):
            raise CampaignError("Campaign rewards are still queued. Try ?cyberstatus to retry delivery before starting anew.")
        if previous.get("champion_role_id") and pending_champion_members(previous):
            raise CampaignError("Champion awards are still queued. Retry ?cyberstatus before starting anew. "
                                "If a recipient left or roles/permissions block delivery, resolve that first; "
                                "the owner may explicitly disable role delivery with ?cyberchampion disable (earned titles remain recorded).")
        state = _new()
        _start_settings(state, (difficulty, length))
        state["champion_role_id"] = previous.get("champion_role_id")
        db.execute("""CREATE TABLE IF NOT EXISTS campaign_completed_archive (
            campaign_id TEXT NOT NULL, guild TEXT NOT NULL, channel TEXT NOT NULL,
            archived_at REAL NOT NULL, data TEXT NOT NULL, PRIMARY KEY(campaign_id,guild,channel))""")
        db.execute("INSERT INTO campaign_completed_archive VALUES(?,?,?,?,?)",
                   (expected_campaign, str(guild), str(channel), time.time(), row[0]))
        store._save(db, guild, channel, state)
        prune_scope(db, guild, channel, "completed")
        return "A new campaign begins. Your previous finale is archived. " + describe(state), state
