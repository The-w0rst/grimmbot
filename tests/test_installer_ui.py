import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock

import install


def test_preview_works_without_installed_packages(tmp_path):
    result = subprocess.run(
        [sys.executable, "-S", str(Path(install.__file__).resolve()), "--preview", "--no-color"],
        cwd=tmp_path, text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert "STEP 1/5" in result.stdout
    assert "STEP 5/5" in result.stdout
    assert "Preview only" in result.stdout
    assert not list(tmp_path.iterdir())


def test_atomic_config_preserves_unknown_and_masks_credentials(tmp_path, monkeypatch, capsys):
    config = tmp_path / "setup.env"
    config.write_text("GRIMM_DISCORD_TOKEN=old-test-token\nCUSTOM_SETTING=keep-me\n")
    monkeypatch.setattr(install, "SETUP_PATH", config)
    monkeypatch.setattr(install, "getpass", lambda prompt: "new-test-token")
    answers = iter(["no", "no", "", "no", "yes"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    data = install.configure_env({"GRIMM_DISCORD_TOKEN"}, "Grimm only")
    assert data["GRIMM_DISCORD_TOKEN"] == "new-test-token"
    assert install.read_existing(config)["CUSTOM_SETTING"] == "keep-me"
    assert install.read_existing(config)["GRIMM_DISCORD_TOKEN"] == "new-test-token"
    assert not install.read_existing(config)["GRIMM_GPT_ENABLED"] == "true"
    rendered = capsys.readouterr().out
    assert "old-test-token" not in rendered and "new-test-token" not in rendered
    if os.name != "nt":
        assert config.stat().st_mode & 0o777 == 0o600


def test_cancelled_review_keeps_existing_config(tmp_path, monkeypatch):
    config = tmp_path / "setup.env"
    original = "GRIMM_DISCORD_TOKEN=keep-old-test-token\n"
    config.write_text(original)
    monkeypatch.setattr(install, "SETUP_PATH", config)
    monkeypatch.setattr(install, "getpass", lambda prompt: "replacement-test-token")
    answers = iter(["n", "n", "", "n", "n"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert install.configure_env({"GRIMM_DISCORD_TOKEN"}, "Grimm only") is None
    assert config.read_text() == original


def test_launch_only_shows_configured_personas(monkeypatch):
    call = MagicMock()
    monkeypatch.setattr(install.subprocess, "call", call)
    monkeypatch.setattr("builtins.input", lambda prompt: "1")
    install.choose_bot({"GRIMM_DISCORD_TOKEN": "fake"})
    assert call.call_args.args[0][-1] == "grimm_bot.py"
