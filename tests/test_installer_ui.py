import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock
from types import SimpleNamespace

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
    monkeypatch.setattr(install.subprocess, "Popen", call)
    monkeypatch.setattr("builtins.input", lambda prompt: "1")
    install.choose_bot({"GRIMM_DISCORD_TOKEN": "fake"})
    assert call.call_args.args[0][-1] == "grimm_bot.py"


def test_new_install_defaults_to_no_ai_without_requesting_an_api_key(monkeypatch, tmp_path, capsys):
    config = tmp_path / "setup.env"
    monkeypatch.setattr(install, "SETUP_PATH", config)
    defaults = []

    def choose(prompt, choices, default):
        defaults.append((prompt, default))
        return default

    monkeypatch.setattr(install, "prompt_choice", choose)
    monkeypatch.setattr(install, "ask_yes", lambda prompt, default=True: prompt == "Save this configuration?")
    requested = []

    def value(label, default="", required=False, secret=False, numeric=False):
        requested.append(label)
        return "test-discord-only-token" if required and secret else default

    monkeypatch.setattr(install, "ask_value", value)
    monkeypatch.setattr(install, "run_discord_checks", MagicMock(side_effect=AssertionError("no online checks")))
    data = install.configure_env({"CURSE_DISCORD_TOKEN"}, "Curse only", "basic")
    assert ("AI key mode", "0") in defaults
    assert data["AI_KEY_MODE"] == "off"
    for persona in ("GRIMM", "BLOOM", "CURSE"):
        assert data[f"{persona}_GPT_ENABLED"] == "false"
    assert all("OpenAI" not in label for label in requested)
    assert "test-discord-only-token" not in capsys.readouterr().out


def test_reconfiguration_keeps_existing_shared_key_and_disabled_switch(monkeypatch, tmp_path, capsys):
    config = tmp_path / "setup.env"
    config.write_text("AI_KEY_MODE=shared\nOPENAI_API_KEY=private-test-key\n"
                      "BLOOM_GPT_ENABLED=false\nBLOOM_DISCORD_TOKEN=private-discord-token\n")
    monkeypatch.setattr(install, "SETUP_PATH", config)
    defaults = []

    def choose(prompt, choices, default):
        defaults.append((prompt, default))
        return default

    monkeypatch.setattr(install, "prompt_choice", choose)
    monkeypatch.setattr(install, "ask_yes", lambda prompt, default=True: (
        default if prompt.startswith("Enable AI replies") else prompt == "Save this configuration?"
    ))
    monkeypatch.setattr(install, "ask_value", lambda label, default="", **kwargs: default)
    data = install.configure_env({"BLOOM_DISCORD_TOKEN"}, "Bloom only", "basic")
    assert ("AI key mode", "1") in defaults
    assert data["AI_KEY_MODE"] == "shared" and data["OPENAI_API_KEY"] == "private-test-key"
    assert data["BLOOM_GPT_ENABLED"] == "false"
    text = capsys.readouterr().out
    assert "private-test-key" not in text and "private-discord-token" not in text


def test_legacy_shared_config_defaults_to_legacy_without_erasing_keys(monkeypatch, tmp_path):
    config = tmp_path / "setup.env"
    config.write_text("OPENAI_API_KEY=legacy-test-key\nGRIMM_DISCORD_TOKEN=legacy-discord-token\n")
    monkeypatch.setattr(install, "SETUP_PATH", config)
    choices = []

    def choose(prompt, options, default):
        choices.append(default)
        return default

    monkeypatch.setattr(install, "prompt_choice", choose)
    monkeypatch.setattr(install, "ask_yes", lambda prompt, default=True: (
        default if prompt.startswith("Enable AI replies") else prompt == "Save this configuration?"
    ))
    monkeypatch.setattr(install, "ask_value", lambda label, default="", **kwargs: default)
    data = install.configure_env({"GRIMM_DISCORD_TOKEN"}, "Grimm only", "basic")
    assert choices == ["2"]
    assert data["AI_KEY_MODE"] == "legacy" and data["OPENAI_API_KEY"] == "legacy-test-key"
    assert data["GRIMM_GPT_ENABLED"] == "true"


def test_local_feature_panel_respects_profile(capsys):
    install.local_features_guidance({"GRIMM_DISCORD_TOKEN"})
    text = capsys.readouterr().out
    assert "PLAY WITHOUT AN AI KEY" in text and "!bond" in text
    assert "?cybercheat" not in text and "~health" not in text
    install.local_features_guidance({"CURSE_DISCORD_TOKEN"})
    text = capsys.readouterr().out
    assert "?cybercheat" in text and "~health" not in text


def test_retained_profiles_and_permission_defaults(monkeypatch, tmp_path):
    config = tmp_path / "setup.env"
    config.write_text("INSTALL_PROFILE=Curse only\nDISCORD_PERMISSION_PRESET=managed_text\n")
    monkeypatch.setattr(install, "SETUP_PATH", config)
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert install.profile_menu() == ("Curse only", {"CURSE_DISCORD_TOKEN"})
    assert install.permission_menu() == "managed_text"


def test_selected_single_profile_limits_launch_even_with_retained_full_squad_tokens(monkeypatch, capsys):
    config = {key: "example-token" for key in install.REQUIRED_VARS}
    config["INSTALL_PROFILE"] = "Curse only"
    calls = MagicMock()
    monkeypatch.setattr(install.subprocess, "Popen", calls)
    monkeypatch.setattr("builtins.input", lambda _: "3")
    install.choose_bot(config)
    output = capsys.readouterr().out
    assert "3  |  Curse" in output
    assert "Full squad" not in output and "Grimm" not in output and "Bloom" not in output
    assert calls.call_args.args[0][-1] == "curse_bot.py"


def test_failed_immediate_preflight_cannot_be_ignored_by_skipping_final_check(monkeypatch, tmp_path, capsys):
    from src import install_preflight
    config = tmp_path / "setup.env"
    monkeypatch.setattr(install, "SETUP_PATH", config)
    monkeypatch.setattr(install, "prompt_choice", lambda _prompt, _choices, default: default)
    monkeypatch.setattr(install, "ask_value", lambda label, default="", **kw:
                        "synthetic-token" if kw.get("required") else default)
    monkeypatch.setattr(install_preflight, "check_token", lambda *_:
                        install_preflight.Check(False, "Curse", "42", ("Missing Message Content Intent.",)))
    approved = {"Verify each Discord bot as you enter its credentials?",
                "Save configuration anyway, without launching?", "Save this configuration?"}
    monkeypatch.setattr(install, "ask_yes", lambda prompt, default=True: prompt in approved)
    result = install.configure_env({"CURSE_DISCORD_TOKEN"}, "Curse only", "basic")
    assert result["_PREFLIGHT_FAILED"] == "true"
    assert "_PREFLIGHT_FAILED" not in install.read_existing(config)
    assert "preflight did not pass" in capsys.readouterr().out
    # Declining a save-only path preserves the existing file exactly.
    before = config.read_bytes()
    approved.remove("Save configuration anyway, without launching?")
    assert install.configure_env({"CURSE_DISCORD_TOKEN"}, "Curse only", "basic") is None
    assert config.read_bytes() == before


def test_successful_final_preflight_clears_prior_failure(monkeypatch, tmp_path):
    config = tmp_path / "setup.env"
    monkeypatch.setattr(install, "SETUP_PATH", config)
    monkeypatch.setattr(install, "prompt_choice", lambda _prompt, _choices, default: default)
    monkeypatch.setattr(install, "prompt_discord_credentials", lambda values, field, *_:
                        values.update({field: "synthetic-token"}) or False)
    monkeypatch.setattr(install, "ask_value", lambda _, default="", **kw: default)
    approved = {"Verify each Discord bot as you enter its credentials?",
                "Verify bot tokens and privileged intents with Discord before saving?", "Save this configuration?"}
    monkeypatch.setattr(install, "ask_yes", lambda prompt, default=True: prompt in approved)
    monkeypatch.setattr(install, "run_discord_checks", lambda *_: True)
    result = install.configure_env({"CURSE_DISCORD_TOKEN"}, "Curse only", "basic")
    assert result and "_PREFLIGHT_FAILED" not in result


def test_interactive_panel_wraps_long_readable_text(monkeypatch, capsys):
    # Mock only the installer's references, not the shared modules that pytest's
    # verbose reporter calls before the fixture tears down.
    monkeypatch.setattr(install, "sys", SimpleNamespace(stdout=SimpleNamespace(isatty=lambda: True)))
    monkeypatch.setattr(install, "shutil", SimpleNamespace(
        get_terminal_size=lambda fallback: os.terminal_size((64, 24)),
    ))
    monkeypatch.setattr(install, "USE_COLOR", False)
    install.panel("TEST", ["Long descriptions should remain readable in the interactive terminal without clipping or overflowing."])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) > 4 and all(len(line) <= 62 for line in lines)
    assert "overflowing." in " ".join(lines)
