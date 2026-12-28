"""Exercise old installer entrypoints without live credentials, Git pulls or bots."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import configure
import generate_env
import install


def test_configure_helper_delegates_to_masked_no_launch_wizard(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["configure.py", "--no-color"])
    seen = []
    monkeypatch.setattr(install, "main", lambda: seen.append(tuple(sys.argv)) or 0)
    assert configure.main() == 0
    assert seen == [("configure.py", "--configure-only", "--no-color")]


def test_generate_env_keeps_private_existing_settings_and_defaults(monkeypatch, tmp_path, capsys):
    config = tmp_path / "setup.env"
    config.write_text("GRIMM_DISCORD_TOKEN=existing-secret\nCUSTOM_SETTING=keep-me\n"
                      "GRIMM_API_KEY_1=legacy-secret\n")
    monkeypatch.setattr(generate_env, "SETUP_PATH", config)
    monkeypatch.setattr(generate_env, "TEMPLATE_PATH", install.TEMPLATE_PATH)
    for field in install.read_existing(install.TEMPLATE_PATH):
        monkeypatch.delenv(field, raising=False)
    monkeypatch.setenv("BLOOM_DISCORD_TOKEN", "fresh-secret")
    monkeypatch.setenv("AI_USER_MINUTE", "7")
    monkeypatch.setenv("UNRELATED_SECRET", "not-for-this-file")
    generate_env.main()
    data = install.read_existing(config)
    assert data["CUSTOM_SETTING"] == "keep-me" and data["GRIMM_DISCORD_TOKEN"] == "existing-secret"
    assert data["BLOOM_DISCORD_TOKEN"] == "fresh-secret" and data["AI_USER_MINUTE"] == "7"
    assert data["AI_KEY_MODE"] == "legacy" and data["GRIMM_GPT_ENABLED"] == "true"
    assert "UNRELATED_SECRET" not in data and "not-for-this-file" not in config.read_text()
    output = capsys.readouterr().out
    for secret in ("existing-secret", "fresh-secret", "legacy-secret"):
        assert secret not in output
    if os.name != "nt":
        assert config.stat().st_mode & 0o777 == 0o600


def test_generate_env_fresh_defaults_are_api_free(monkeypatch, tmp_path):
    monkeypatch.setattr(generate_env, "SETUP_PATH", tmp_path / "setup.env")
    for field in install.read_existing(install.TEMPLATE_PATH):
        monkeypatch.delenv(field, raising=False)
    monkeypatch.setenv("CURSE_DISCORD_TOKEN", "fresh-discord-token")
    generate_env.main()
    values = install.read_existing(tmp_path / "setup.env")
    assert values["AI_KEY_MODE"] == "off"
    assert not any(values[key] == "true" for key in ("GRIMM_GPT_ENABLED", "BLOOM_GPT_ENABLED", "CURSE_GPT_ENABLED"))


def test_without_dotenv_reads_own_quoted_credentials_without_corrupting_them(tmp_path):
    path = tmp_path / "setup.env"
    values = {"CUSTOM_SETTING": 'quote" backslash\\ and\nnewline', "GRIMM_DISCORD_TOKEN": "synthetic-example"}
    install.write_config(values, path)
    result = subprocess.run(
        [sys.executable, "-S", "-c", "import sys; from pathlib import Path; import install; "
         "assert install.read_existing(Path(sys.argv[1])) == " + repr(values), str(path)],
        cwd=Path(install.__file__).resolve().parent, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="POSIX shell fixture")
def test_shell_helpers_select_venv_and_do_not_reconfigure_or_pull_directly(tmp_path):
    root = Path(install.__file__).resolve().parent
    (tmp_path / "install.py").write_text("# not executed; captured by fake Python")
    venv = tmp_path / ".venv" / "bin"
    venv.mkdir(parents=True)
    python = venv / "python"
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    python.chmod(0o700)
    for name, args, expected in (
        ("update.sh", ["--no-color"], ["install.py", "--update", "--no-color"]),
        ("setup.sh", ["--preview"], ["install.py", "--preview"]),
    ):
        script = tmp_path / name
        shutil.copyfile(root / name, script)
        result = subprocess.run(["bash", str(script), *args], cwd=tmp_path, text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip().splitlines() == expected
