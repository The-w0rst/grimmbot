import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import discord
from discord.ext import commands

import diagnostics
import install
from src.api_utils import ApiKeyCycle
from cogs import gpt_cog, cyberpunk_campaign_cog


def test_diagnostics_uses_installer_config(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.mkdir()
    (config / "setup.env").write_text("DIAGNOSTICS_TEST=yes\n")
    monkeypatch.setattr(diagnostics, "BASE_PATH", tmp_path)
    assert diagnostics.check_env_file()
    assert "config/setup.env" in diagnostics.REQUIRED_FILES


def test_install_all_starts_only_supervisor(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *args: "5")
    popen = MagicMock()
    monkeypatch.setattr(install.subprocess, "Popen", popen)
    install.choose_bot()
    assert popen.call_count == 1
    assert popen.call_args.args[0][-1] == "goon_bot.py"


@pytest.mark.asyncio
@pytest.mark.parametrize("module,classname", [
    (gpt_cog, "GPTCog"),
    (cyberpunk_campaign_cog, "CyberpunkCampaignCog"),
])
async def test_gpt_uses_async_sdk(monkeypatch, tmp_path, module, classname):
    from src import ai_budget, ai_client
    monkeypatch.setattr(ai_budget, "DB_PATH", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(ai_budget, "PAUSE_PATH", tmp_path / "paused")
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
    cog = getattr(module, classname)(bot)
    monkeypatch.setattr(module, "OPENAI_KEY_CYCLE", ApiKeyCycle(["test-key"]))
    completed = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="test reply"))]
    )
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=completed)
    monkeypatch.setattr(ai_client.openai, "AsyncOpenAI", MagicMock(return_value=client))
    if module is gpt_cog:
        response = await cog._chatgpt("hello")
    else:
        response = await cog._chatgpt(None, "tester", "hello")
    assert response == "test reply"
    client.chat.completions.create.assert_awaited_once()


def test_bloom_import_does_not_login(monkeypatch):
    monkeypatch.setattr(commands.Bot, "run", MagicMock(side_effect=AssertionError("login")))
    module = importlib.import_module("bloom_bot")
    assert callable(module.perform_drama)
