"""Use a local Git mirror to test user-facing update review without internet."""
import subprocess
import sys
from unittest.mock import Mock

import pytest

import install
from src.runtime_lock import RuntimeLock
from src.update_preview import preview_update


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()


@pytest.fixture
def repositories(tmp_path):
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q")
    git(upstream, "config", "user.name", "Preview Tester")
    git(upstream, "config", "user.email", "preview@example.invalid")
    (upstream / "requirements").mkdir()
    (upstream / "requirements/base.txt").write_text("discord.py==2.5.2\n", encoding="utf-8")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "initial source")
    local = tmp_path / "installed"
    git(tmp_path, "clone", "-q", str(upstream), str(local))
    (upstream / "requirements/base.txt").write_text("discord.py==2.7.1\n", encoding="utf-8")
    git(upstream, "commit", "-qam", "voice compatibility")
    return upstream, local


def test_update_review_lists_actual_commits_and_dependency_changes_without_mutation(repositories):
    upstream, local = repositories
    previous = git(local, "rev-parse", "HEAD")
    old_refs = git(local, "for-each-ref")
    snapshot = {file.relative_to(local).as_posix(): file.read_bytes()
                for file in local.rglob("*") if file.is_file()}
    ready, lines = preview_update(local)
    assert ready
    report = "\n".join(lines)
    assert previous[:12] in report and git(upstream, "rev-parse", "HEAD")[:12] in report
    assert "voice compatibility" in report and "requirements/base.txt" in report
    assert "- discord.py==2.5.2" in report and "+ discord.py==2.7.1" in report
    assert git(local, "for-each-ref") == old_refs and git(local, "rev-parse", "HEAD") == previous
    # No FETCH_HEAD or changed remote tracking ref in the installation.
    assert snapshot == {file.relative_to(local).as_posix(): file.read_bytes()
                        for file in local.rglob("*") if file.is_file()}


def test_update_refused_if_local_dirty(repositories):
    _, local = repositories
    (local / "uncommitted.txt").write_text("keep existing user work", encoding="utf-8")
    ready, lines = preview_update(local)
    assert not ready and "uncommitted changes" in "\n".join(lines)


def test_update_cli_rejects_running_bots_before_pull(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(install, "ROOT", tmp_path)
    monkeypatch.setattr(install.os, "chdir", Mock())
    monkeypatch.setattr(sys, "argv", ["install.py", "--update", "--no-color"])
    monkeypatch.setattr(install.subprocess, "check_output", Mock(return_value=""))
    pull = Mock()
    monkeypatch.setattr(install.subprocess, "check_call", pull)
    lock = RuntimeLock("bloom", config)
    assert lock.acquire()
    try:
        assert install.main() == 1
        pull.assert_not_called()
        assert "runtime lock is active" in capsys.readouterr().out
    finally:
        lock.close()


def test_update_dependency_failure_never_launches_bots(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(install, "ROOT", tmp_path)
    monkeypatch.setattr(install.os, "chdir", Mock())
    monkeypatch.setattr(sys, "argv", ["install.py", "--update", "--no-color"])
    monkeypatch.setattr(install.subprocess, "check_output", Mock(return_value=""))
    monkeypatch.setattr(install.subprocess, "check_call", Mock())
    call = Mock(return_value=2)
    monkeypatch.setattr(install.subprocess, "call", call)
    assert install.main() == 2
    call.assert_called_once()
    assert "--repair" in call.call_args.args[0]
    assert "Do not start the bots" in capsys.readouterr().out
