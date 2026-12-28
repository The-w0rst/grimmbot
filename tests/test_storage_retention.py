import json
import sqlite3

from src.campaign import CampaignStore, QUESTS
from src.campaign_archive import archive_campaigns, snapshot_campaigns
from src.campaign_restart import start_new_campaign
from src.campaign_hall import HallStore, finale_pages
from src.campaign_retention import AUDIT_LIMIT, prune_audit
from src.storage_health import storage_report


def complete(store, guild=1, channel=2):
    state = store.load(guild, channel)
    state["chapter"] = len(QUESTS)
    state["ending"] = "Victory"
    with sqlite3.connect(store.path) as db:
        store._save(db, guild, channel, state)
    return state


def test_rolling_recovery_and_finale(tmp_path):
    store = CampaignStore(tmp_path / "campaigns.sqlite3")
    store.apply(1, 2, 3, "create", "solo", "secret")
    store.apply(9, 2, 7, "create", "medic")
    for _ in range(8):
        old = complete(store)
        _, current = start_new_campaign(store, 1, 2, old["campaign_id"], "medium", "short")
        with sqlite3.connect(store.path) as db:
            assert db.execute("SELECT COUNT(*) FROM campaign_completed_archive").fetchone()[0] == 1
            assert json.loads(db.execute("SELECT data FROM campaign_completed_archive").fetchone()[0]) == old
            CampaignStore._checkpoint(db, 1, 2, current["campaign_id"], 0, 0, json.dumps(current))
            compact = json.loads(db.execute("SELECT data FROM campaign_completed_archive").fetchone()[0])
            assert "journal" not in compact and "inventory" not in json.dumps(compact) and "secret" not in json.dumps(compact)
            assert finale_pages(compact) == finale_pages(old)
            assert db.execute("SELECT COUNT(*) FROM campaign_checkpoints").fetchone()[0] == 1
        store.apply(1, 2, 3, "create", "solo", "secret")
    archive_campaigns(store.path, 1, snapshot_campaigns(store.path, 1))
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM campaign_checkpoints").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM campaign_reset_archive").fetchone()[0] == 1
        assert "version" in json.loads(db.execute("SELECT data FROM campaign_reset_archive").fetchone()[0])
    assert store.load(9, 2)["players"]["7"]["class"] == "Medic"


def test_migration_of_old_archives_and_audit(tmp_path):
    store = CampaignStore(tmp_path / "campaigns.sqlite3")
    store.apply(1, 2, 3, "create", "solo")
    state = complete(store)
    raw = json.dumps(state)
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TABLE campaign_retention_v1")
        db.execute("CREATE TABLE campaign_completed_archive(campaign_id TEXT,guild TEXT,channel TEXT,archived_at REAL,data TEXT)")
        for n in range(8):
            db.execute("INSERT INTO campaign_completed_archive VALUES(?,?,?,?,?)",
                       (str(n), "1", "2", n, json.dumps({**state, "campaign_id": str(n)})))
        db.execute("CREATE TABLE campaign_checkpoints(guild TEXT,channel TEXT,campaign_id TEXT,revision INTEGER,chapter INTEGER,data TEXT)")
        for n in range(5):
            db.execute("INSERT INTO campaign_checkpoints VALUES(?,?,?,?,?,?)", ("1", "2", state["campaign_id"], n, n, raw))
        db.execute("CREATE TABLE campaign_test_audit(guild TEXT,channel TEXT)")
        db.executemany("INSERT INTO campaign_test_audit VALUES(?,?)", [("1", "2")] * (AUDIT_LIMIT + 20))
        db.execute("INSERT INTO campaign_test_audit VALUES('9','2')")
    assert store.load(1, 2) == state
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT revision FROM campaign_checkpoints").fetchall() == [(4,)]
        assert db.execute("SELECT campaign_id FROM campaign_completed_archive").fetchall() == [("7",)]
        assert "version" not in json.loads(db.execute("SELECT data FROM campaign_completed_archive").fetchone()[0])
        assert db.execute("SELECT COUNT(*) FROM campaign_test_audit WHERE guild='1'").fetchone()[0] == AUDIT_LIMIT
        prune_audit(db, 1, 2)
        assert db.execute("SELECT COUNT(*) FROM campaign_test_audit WHERE guild='9'").fetchone()[0] == 1


def test_storage_health_is_read_only_and_reports_counts(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    store = CampaignStore(config / "campaigns.sqlite3")
    store.apply(1, 2, 3, "create", "solo", "NEVER DISPLAY ME")
    path = store.path
    before = path.read_bytes()
    healthy, lines = storage_report(tmp_path)
    assert healthy and "Active campaign saves: 1" in lines
    assert "Full recovery snapshots: 0" in lines
    assert "NEVER DISPLAY ME" not in repr(lines)
    assert before == path.read_bytes()


def test_hall_retains_bounded_receipts_and_pending(tmp_path, monkeypatch):
    from src import campaign_hall
    monkeypatch.setattr(campaign_hall, "MAX_DELIVERED", 3)
    monkeypatch.setattr(campaign_hall, "MAX_PENDING", 12)
    store = HallStore(tmp_path / "hall.sqlite3")
    scope = ("1", "2", "3")
    for i in range(15):
        store.enqueue(scope, "current", [(f"turn:{i}", "public result")])
        row = store.claim(scope)
        assert row
        store.finish(row[0], row[-1], True)
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM hall").fetchone()[0] == 3
    for i in range(20):
        store.enqueue(scope, "current", [(f"pending:{i}", "public result")])
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM hall WHERE body IS NOT NULL").fetchone()[0] == 4
