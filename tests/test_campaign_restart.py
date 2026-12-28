from contextlib import closing
import json

import pytest

from src.campaign import CampaignError, CampaignStore, QUESTS
from src.campaign_restart import start_new_campaign


def complete(store, guild=1, channel=2):
    _, previous = store.apply(guild, channel, 3, "create", "solo", "")
    previous["chapter"] = len(QUESTS)
    previous["ending"] = "City saved."
    previous["cheat_assisted"] = True
    with closing(store._connect()) as db, db:
        store._save(db, guild, channel, previous)
    return previous


def test_completed_rollover_is_atomic_and_preserves_archive(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3")
    previous = complete(store)
    store.apply(1, 5, 3, "create", "ghost", "")
    _, state = start_new_campaign(store, 1, 2, previous["campaign_id"], "hard", "long")
    assert state["campaign_id"] != previous["campaign_id"]
    assert state["difficulty"] == "hard" and state["length"] == "long"
    assert not state["players"] and not state["cheat_assisted"]
    assert state["chapter"] == 0
    assert store.load(1, 5)["players"]["3"]["class"] == "Ghost"
    with closing(store._connect()) as db:
        row = db.execute("SELECT data FROM campaign_completed_archive").fetchone()
        assert json.loads(row[0])["ending"] == "City saved."
    with pytest.raises(CampaignError):
        start_new_campaign(store, 1, 2, previous["campaign_id"], "medium", "short")
    assert store.load(1, 2)["campaign_id"] == state["campaign_id"]


def test_refuses_incomplete_invalid_and_pending_rewards(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3")
    _, ongoing = store.apply(1, 2, 3, "create", "solo", "")
    with pytest.raises(CampaignError):
        start_new_campaign(store, 1, 2, ongoing["campaign_id"], "medium", "medium")
    previous = complete(store, channel=4)
    with pytest.raises(CampaignError):
        start_new_campaign(store, 1, 4, previous["campaign_id"], "invalid", "medium")
    previous["reward_outbox"] = [{"delivered": False}]
    with closing(store._connect()) as db, db:
        store._save(db, 1, 4, previous)
    with pytest.raises(CampaignError, match="queued"):
        start_new_campaign(store, 1, 4, previous["campaign_id"], "medium", "medium")
    assert store.load(1, 4)["campaign_id"] == previous["campaign_id"]
