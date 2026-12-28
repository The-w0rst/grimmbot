"""Transition backups are private, bounded, and atomic with the live turn."""
import json
import sqlite3

import pytest

from src.campaign import CampaignStore
from src.campaign_archive import archive_campaigns, snapshot_campaigns


class High:
    def randint(self, low, high):
        return high


def rows(store):
    with sqlite3.connect(store.path) as db:
        return db.execute("SELECT chapter, revision, data FROM campaign_checkpoints ORDER BY revision").fetchall()


def test_previous_chapter_snapshot_is_atomic_and_archive_remains_authoritative(tmp_path, monkeypatch):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    store.apply(1, 10, 100, "start", "medium", "short")
    store.apply(1, 10, 100, "create", "solo")
    before = store.load(1, 10)
    original = store._save

    def failed(*_args):
        raise sqlite3.Error("failed commit")

    monkeypatch.setattr(store, "_save", failed)
    with pytest.raises(sqlite3.Error):
        store.apply(1, 10, 100, "act", "combat", "advance")
    assert store.load(1, 10) == before
    with sqlite3.connect(store.path) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='campaign_checkpoints'").fetchall()

    monkeypatch.setattr(store, "_save", original)
    store.apply(1, 10, 100, "act", "combat", "advance")
    data = rows(store)
    assert len(data) == 1 and data[0][:2] == (0, before["revision"])
    assert json.loads(data[0][2]) == before
    for _ in range(4):
        store.apply(1, 10, 100, "act", "combat", "advance")
    assert len(rows(store)) == 1
    state = store.load(1, 10)
    assert state["chapter"] == 5
    with sqlite3.connect(store.path) as db:
        CampaignStore._checkpoint(db, 1, 10, state["campaign_id"], 999, 5, "{}")
    assert len(rows(store)) == 1
    assert rows(store)[-1][1] == 999
    assert archive_campaigns(store.path, 1, snapshot_campaigns(store.path, 1)) == 1
    assert rows(store) == []
    assert store.load(1, 10) is None
    with sqlite3.connect(store.path) as db:
        archived = db.execute("SELECT data FROM campaign_reset_archive").fetchone()
    assert json.loads(archived[0]) == state
