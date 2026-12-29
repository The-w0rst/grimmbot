import sqlite3

import pytest

from src.campaign import CampaignStore
from src.campaign_archive import snapshot_campaigns, archive_campaigns


def test_campaign_reset_archives_exact_guild_and_preserves_others(tmp_path):
    path = tmp_path / "campaigns.sqlite3"
    db = CampaignStore(path)
    db.apply(1, 2, 3, "create", "solo", "first sheet")
    db.apply(1, 4, 5, "create", "medic", "second sheet")
    db.apply(9, 2, 3, "create", "ghost", "other guild")
    original = db.load(1, 2)
    other = db.load(9, 2)
    snap = snapshot_campaigns(path, 1)
    assert len(snap) == 2 and len(snap[0][1]) == 64
    assert "first sheet" not in repr(snap)
    assert archive_campaigns(path, 1, snap) == 2
    assert db.load(1, 2) is None and db.load(1, 4) is None
    assert db.load(9, 2) == other
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT guild, channel, data FROM campaign_reset_archive ORDER BY channel").fetchall()
    assert len(rows) == 2 and rows[0][:2] == ("1", "2")
    import json
    assert json.loads(rows[0][2]) == original
    with pytest.raises(ValueError, match="changed"):
        archive_campaigns(path, 1, snap)
    assert archive_campaigns(path, 1, ()) == 0


def test_changed_campaign_and_new_channel_stop_the_reset(tmp_path):
    path = tmp_path / "campaigns.sqlite3"
    db = CampaignStore(path)
    db.apply(1, 2, 3, "start")
    snap = snapshot_campaigns(path, 1)
    db.apply(1, 2, 3, "create", "solo", "")
    with pytest.raises(ValueError, match="changed"):
        archive_campaigns(path, 1, snap)
    snap = snapshot_campaigns(path, 1)
    db.apply(1, 4, 3, "start")
    with pytest.raises(ValueError, match="changed"):
        archive_campaigns(path, 1, snap)
    assert db.load(1, 2) and db.load(1, 4)


def test_missing_database_is_not_created(tmp_path):
    path = tmp_path / "campaigns.sqlite3"
    assert snapshot_campaigns(path, 1) == ()
    assert archive_campaigns(path, 1, ()) == 0
    assert not path.exists()


def _complete(db, guild, channel):
    from src.campaign import QUESTS
    import json
    db.apply(guild, channel, 100, "create", "solo", "test")
    with sqlite3.connect(db.path) as conn:
        row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                           (str(guild), str(channel))).fetchone()
        state = json.loads(row[0])
        state["chapter"] = len(QUESTS)
        state["ending"] = "Test victory"
        conn.execute("UPDATE campaigns SET data=? WHERE guild=? AND channel=?",
                     (json.dumps(state), str(guild), str(channel)))


def test_completed_campaign_only_exact_archive_scope_and_durable_reset_id(tmp_path):
    from src.campaign_archive import snapshot_completed_campaign, archive_completed_campaign
    db = CampaignStore(tmp_path / "campaigns.sqlite3")
    _complete(db, 1, 2)
    _complete(db, 1, 3)
    _complete(db, 9, 2)
    original = db.load(1, 2)
    snap = snapshot_completed_campaign(db.path, 1, 2)
    assert len(snap) == 1 and snap[0][0] == "2"
    # Changes to other campaigns do not invalidate this exact scope.
    db.apply(1, 3, 101, "start")
    reset_id = archive_completed_campaign(db.path, 1, 2, snap)
    assert db.load(1, 2) is None and db.load(1, 3) and db.load(9, 2)
    with sqlite3.connect(db.path) as conn:
        row = conn.execute("SELECT reset_id,guild,channel,data FROM campaign_reset_archive").fetchone()
    import json
    assert row[:3] == (reset_id, "1", "2") and json.loads(row[3]) == original
    with pytest.raises(ValueError, match="No saved"):
        archive_completed_campaign(db.path, 1, 2, snap)


def test_completed_only_refuses_unfinished_pending_rewards_and_stale_save(tmp_path):
    from src.campaign_archive import snapshot_completed_campaign, archive_completed_campaign
    import json
    db = CampaignStore(tmp_path / "campaigns.sqlite3")
    db.apply(1, 2, 100, "start")
    with pytest.raises(ValueError, match="completed"):
        snapshot_completed_campaign(db.path, 1, 2)
    _complete(db, 1, 3)
    snap = snapshot_completed_campaign(db.path, 1, 3)
    with sqlite3.connect(db.path) as conn:
        state = json.loads(conn.execute("SELECT data FROM campaigns WHERE guild='1' AND channel='3'").fetchone()[0])
        state["reward_outbox"] = [{"delivered": False}]
        conn.execute("UPDATE campaigns SET data=? WHERE guild='1' AND channel='3'", (json.dumps(state),))
    with pytest.raises(ValueError, match="pending"):
        archive_completed_campaign(db.path, 1, 3, snap)
    state["reward_outbox"] = [{"delivered": True}]
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE campaigns SET data=? WHERE guild='1' AND channel='3'", (json.dumps(state),))
    with pytest.raises(ValueError, match="changed"):
        archive_completed_campaign(db.path, 1, 3, snap)
    assert db.load(1, 2) and db.load(1, 3)


def test_hard_reset_refuses_undelivered_earned_collectibles_and_preserves_other_guild(tmp_path):
    from src.campaign_archive import hall_reset_cutoff
    import json
    path = tmp_path / "campaign.sqlite3"
    db = CampaignStore(path)
    db.apply(1, 2, 3, "create", "solo", "first sheet")
    db.apply(9, 2, 5, "create", "ghost", "another")
    with sqlite3.connect(path) as conn:
        original = json.loads(conn.execute("SELECT data FROM campaigns WHERE guild='1'").fetchone()[0])
        original["reward_outbox"] = [{"delivered": False}]
        conn.execute("UPDATE campaigns SET data=? WHERE guild='1'", (json.dumps(original),))
    with pytest.raises(ValueError, match="pending"):
        snapshot_campaigns(path, 1, hard_reset=True)
    with pytest.raises(ValueError, match="pending"):
        archive_campaigns(path, 1, snapshot_campaigns(path, 1), hard_reset=True)
    assert hall_reset_cutoff(path, 1) is None and hall_reset_cutoff(path, 9) is None
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0] == 2
