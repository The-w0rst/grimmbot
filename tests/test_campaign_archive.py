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
