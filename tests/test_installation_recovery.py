"""Real local-file recovery tests; no Discord, credentials, or external network."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import zipfile

import pytest

import install
from src import installation_recovery as recovery
from src.runtime_lock import RESTORE_PENDING, RuntimeLock


def make_db(path, value):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sample (value TEXT)")
        db.execute("DELETE FROM sample")
        db.execute("INSERT INTO sample VALUES (?)", (value,))


def read_db(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT value FROM sample").fetchone()[0]


@pytest.fixture
def installation(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    make_db(config / "campaigns.sqlite3", "old campaign")
    make_db(config / "gift_schedule.sqlite3", "collectibles retained")
    (config / "guild_layouts.json").write_text('{"test": 1}', encoding="utf-8")
    (config / "setup.env").write_text("DISCORD_TOKEN=credential-not-in-archive", encoding="utf-8")
    (config / "ai_paused.flag").write_text("keep-paused", encoding="utf-8")
    make_db(config / "ai_usage.sqlite3", "never rewind budget")
    (tmp_path / "media.wav").write_bytes(b"never archive media")
    return tmp_path, config


def test_one_rolling_verified_bundle_and_preserve_on_corruption(installation):
    root, config = installation
    first = recovery.create_backup(root)
    bundle = config / recovery.BUNDLE
    with zipfile.ZipFile(bundle) as archive:
        assert set(archive.namelist()) == {recovery.MANIFEST, "campaigns.sqlite3", "gift_schedule.sqlite3", "guild_layouts.json"}
        for name in archive.namelist():
            assert b"credential-not-in-archive" not in archive.read(name)
    assert recovery.preview_restore(root)[0] == first
    make_db(config / "campaigns.sqlite3", "second snapshot")
    second = recovery.create_backup(root)
    assert second["files"]["campaigns.sqlite3"] != first["files"]["campaigns.sqlite3"]
    assert [path.name for path in config.glob("*.zip")] == [recovery.BUNDLE]
    assert not (config / recovery.BUILD).exists()
    old_bundle = bundle.read_bytes()
    (config / "guild_layouts.json").write_text("bad json", encoding="utf-8")
    with pytest.raises(recovery.RecoveryError, match="Invalid JSON"):
        recovery.create_backup(root)
    assert bundle.read_bytes() == old_bundle
    assert not (config / recovery.BUILD).exists()


def test_sqlite_snapshot_includes_committed_wal(installation):
    root, config = installation
    path = config / "campaigns.sqlite3"
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("UPDATE sample SET value='committed WAL'")
        db.commit()
        assert Path(str(path) + "-wal").exists()
        recovery.create_backup(root)
    finally:
        db.close()
    make_db(path, "later value")
    expected = recovery.preview_restore(root)
    recovery.restore_backup(root, *expected)
    assert read_db(path) == "committed WAL"
    assert not (config / recovery.TRANSACTION).exists()
    assert read_db(config / "gift_schedule.sqlite3") == "collectibles retained"


def test_exact_restore_leaves_credentials_media_and_budget_untouched(installation):
    root, config = installation
    recovery.create_backup(root)
    make_db(config / "campaigns.sqlite3", "new campaign")
    make_db(config / "gift_schedule.sqlite3", "new collectibles")
    make_db(config / "judge_cases.sqlite3", "new local state absent in snapshot")
    (config / "guild_layouts.json.bak").write_text("later backup", encoding="utf-8")
    make_db(config / "ai_usage.sqlite3", "new usage budget")
    (config / "setup.env").write_text("DISCORD_TOKEN=changed-credential", encoding="utf-8")
    before = {path.name: path.read_bytes() for path in config.iterdir() if path.is_file()}
    manifest, replace, remove, fingerprint = recovery.preview_restore(root)
    assert before == {path.name: path.read_bytes() for path in config.iterdir() if path.is_file()}
    assert "judge_cases.sqlite3" in remove and "guild_layouts.json.bak" in remove
    assert "setup.env" not in replace and "ai_usage.sqlite3" not in replace
    recovery.restore_backup(root, manifest, replace, remove, fingerprint)
    assert read_db(config / "campaigns.sqlite3") == "old campaign"
    assert read_db(config / "gift_schedule.sqlite3") == "collectibles retained"
    assert read_db(config / "ai_usage.sqlite3") == "new usage budget"
    assert (config / "setup.env").read_text(encoding="utf-8") == "DISCORD_TOKEN=changed-credential"
    assert (config / "ai_paused.flag").read_text(encoding="utf-8") == "keep-paused"
    assert (root / "media.wav").exists()
    assert not (config / "judge_cases.sqlite3").exists()
    assert not (config / "guild_layouts.json.bak").exists()
    assert not (config / recovery.TRANSACTION).exists()


def test_running_bot_refuses_backup_and_restore(installation):
    root, config = installation
    recovery.create_backup(root)
    expected = recovery.preview_restore(root)
    lock = RuntimeLock("curse", config)
    assert lock.acquire()
    try:
        with pytest.raises(recovery.RecoveryError, match="runtime lock is active"):
            recovery.create_backup(root)
        with pytest.raises(recovery.RecoveryError, match="runtime lock is active"):
            recovery.restore_backup(root, *expected)
    finally:
        lock.close()
    assert read_db(config / "campaigns.sqlite3") == "old campaign"


def test_restore_failure_rolls_back_originals(installation, monkeypatch):
    root, config = installation
    recovery.create_backup(root)
    make_db(config / "campaigns.sqlite3", "newer campaign")
    make_db(config / "judge_cases.sqlite3", "later local state")
    expected = recovery.preview_restore(root)
    replace = recovery.os.replace

    def fail_once(source, target):
        if Path(source).parent.name == "new" and Path(target).name == "gift_schedule.sqlite3":
            raise OSError("simulated filesystem fault")
        replace(source, target)

    monkeypatch.setattr(recovery.os, "replace", fail_once)
    with pytest.raises(OSError):
        recovery.restore_backup(root, *expected)
    assert read_db(config / "campaigns.sqlite3") == "newer campaign"
    assert read_db(config / "judge_cases.sqlite3") == "later local state"
    assert not (config / recovery.TRANSACTION).exists()


def test_database_handles_closed_before_restore_moves(installation, monkeypatch):
    root, config = installation
    opened = set()
    connect = sqlite3.connect
    replace = recovery.os.replace

    class TrackedConnection(sqlite3.Connection):
        def close(self):
            super().close()
            opened.discard(self)

    def tracked_connect(*args, **kwargs):
        db = connect(*args, **kwargs, factory=TrackedConnection)
        opened.add(db)
        return db

    def checked_replace(source, target):
        if Path(source).suffix == ".sqlite3" or Path(target).suffix == ".sqlite3":
            assert not opened, "Database connections must close before moving recovery files"
        return replace(source, target)

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    monkeypatch.setattr(recovery.os, "replace", checked_replace)
    recovery.create_backup(root)
    make_db(config / "campaigns.sqlite3", "newer campaign")
    expected = recovery.preview_restore(root)
    recovery.restore_backup(root, *expected)
    assert read_db(config / "campaigns.sqlite3") == "old campaign"
    assert not opened


def test_locked_original_rolls_back_prior_moves(installation, monkeypatch):
    root, config = installation
    recovery.create_backup(root)
    make_db(config / "campaigns.sqlite3", "newer campaign")
    make_db(config / "gift_schedule.sqlite3", "newer collectibles")
    expected = recovery.preview_restore(root)
    replace = recovery.os.replace

    def locked_original(source, target):
        if Path(source).name == "gift_schedule.sqlite3" and Path(target).parent.name == "old":
            raise PermissionError("simulated Windows file-sharing violation")
        return replace(source, target)

    monkeypatch.setattr(recovery.os, "replace", locked_original)
    with pytest.raises(PermissionError):
        recovery.restore_backup(root, *expected)
    assert read_db(config / "campaigns.sqlite3") == "newer campaign"
    assert read_db(config / "gift_schedule.sqlite3") == "newer collectibles"
    assert not (config / recovery.TRANSACTION).exists()


def test_interrupted_restore_blocks_runtime_and_recovers(installation):
    root, config = installation
    txn = config / recovery.TRANSACTION
    old = txn / "old"
    old.mkdir(parents=True)
    (txn / "new").mkdir()
    (config / "campaigns.sqlite3").replace(old / "campaigns.sqlite3")
    make_db(config / "campaigns.sqlite3", "incomplete replacement")
    make_db(config / "judge_cases.sqlite3", "partially installed")
    (txn / "journal.json").write_text(json.dumps({
        "version": recovery.VERSION, "phase": "installing",
        "originals": {"campaigns.sqlite3": True, "judge_cases.sqlite3": False},
    }), encoding="utf-8")
    with pytest.raises(SystemExit) as fault:
        RuntimeLock("grimm", config).acquire()
    assert fault.value.code == RESTORE_PENDING
    assert recovery.recover_interrupted(root)
    assert read_db(config / "campaigns.sqlite3") == "old campaign"
    assert not (config / "judge_cases.sqlite3").exists()
    assert not txn.exists()


def test_interrupted_rollback_cleanup_is_retryable(installation):
    root, config = installation
    txn = config / recovery.TRANSACTION
    txn.mkdir()
    (txn / "journal.json").write_text(json.dumps({
        "version": recovery.VERSION, "phase": "rolled_back",
        "originals": {"campaigns.sqlite3": True},
    }), encoding="utf-8")
    # An interruption after the original state was restored and the old
    # directory removed must not wedge startup indefinitely.
    assert recovery.recover_interrupted(root)
    assert read_db(config / "campaigns.sqlite3") == "old campaign"
    assert not txn.exists()


@pytest.mark.parametrize("change", ["database", "wal", "bot_launch"])
def test_same_file_plan_change_rejects_restore(installation, change):
    root, config = installation
    recovery.create_backup(root)
    path = config / "campaigns.sqlite3"
    wal = config / "campaigns.sqlite3-wal"
    if change == "wal":
        wal.write_bytes(b"prior contents")
    expected = recovery.preview_restore(root)
    if change == "database":
        make_db(path, "changed progress")
    elif change == "wal":
        wal.write_bytes(b"new WAL contents")
    else:
        with RuntimeLock("grimm", config):
            pass
    before = path.read_bytes()
    with pytest.raises(recovery.RecoveryError, match="changed after preview"):
        recovery.restore_backup(root, *expected)
    assert path.read_bytes() == before
    assert not (config / recovery.TRANSACTION).exists()


def test_stale_preview_and_oversized_archive_entries_refused(installation):
    root, config = installation
    recovery.create_backup(root)
    expected = recovery.preview_restore(root)
    make_db(config / "judge_cases.sqlite3", "created after preview")
    with pytest.raises(recovery.RecoveryError, match="changed after preview"):
        recovery.restore_backup(root, *expected)
    assert read_db(config / "judge_cases.sqlite3") == "created after preview"
    assert not (config / recovery.TRANSACTION).exists()
    bundle = config / recovery.BUNDLE
    with zipfile.ZipFile(bundle, "a") as archive:
        archive.writestr("../setup.env", "bad archive")
    with pytest.raises(recovery.RecoveryError, match="unapproved path"):
        recovery.preview_restore(root)
    assert (config / "setup.env").read_text(encoding="utf-8") == "DISCORD_TOKEN=credential-not-in-archive"


def test_backup_refuses_symlink_that_points_outside_installation(installation):
    root, config = installation
    target = root / "unrelated.db"
    make_db(target, "outside file")
    path = config / "judge_cases.sqlite3"
    try:
        path.symlink_to(target)
    except (NotImplementedError, OSError):
        pytest.skip("Symlinks require elevated permissions on this system")
    with pytest.raises(recovery.RecoveryError, match="linked"):
        recovery.create_backup(root)
    assert read_db(target) == "outside file"


def test_restore_cli_requires_typed_confirmation(installation, monkeypatch, capsys):
    root, config = installation
    monkeypatch.setattr(install, "ROOT", root)
    monkeypatch.setattr(sys, "argv", ["install.py", "--backup", "--no-color"])
    monkeypatch.setattr(install, "ask_yes", lambda *a: True)
    assert install.main() == 0
    make_db(config / "campaigns.sqlite3", "new campaign")
    monkeypatch.setattr(sys, "argv", ["install.py", "--restore", "--no-color"])
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert install.main() == 0
    assert read_db(config / "campaigns.sqlite3") == "new campaign"
    monkeypatch.setattr("builtins.input", lambda _: "RESTORE")
    assert install.main() == 0
    assert read_db(config / "campaigns.sqlite3") == "old campaign"
    rendered = capsys.readouterr().out
    assert "cannot rewind Discord" in rendered and "credential-not-in-archive" not in rendered
