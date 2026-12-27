from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.gpt_cog import GPTCog
from cogs import gpt_cog
from src import command_routing, health
from src.api_utils import ApiKeyCycle


@pytest.mark.asyncio
async def test_ai_command_uses_persona_settings_and_work_safe_context(monkeypatch):
    bot = NS(squad_persona="curse")
    cog = GPTCog(bot)
    cog.key_cycle = ApiKeyCycle(["fake-test-key"])
    monkeypatch.setattr(gpt_cog.personality, "prompt", lambda persona: f"Custom {persona}")
    monkeypatch.setenv("CURSE_OPENAI_MODEL", "test-persona-model")
    completion = AsyncMock(return_value=NS(choices=[NS(message=NS(content="hello"))]))
    monkeypatch.setattr(gpt_cog, "chat_completion", completion)
    result = await cog._chatgpt("hello", NS(channel=NS(name="non-gooning")))
    assert result == "hello"
    params = completion.call_args.kwargs
    assert params["model"] == "test-persona-model"
    assert "Custom curse" in params["messages"][0]["content"]
    assert "work-safe" in params["messages"][0]["content"]


@pytest.mark.parametrize("name", ["new-here", "starboard", "neon-goon-city", "bot-logs"])
def test_automatic_replies_respect_channel_boundaries(monkeypatch, name):
    monkeypatch.setattr(command_routing, "private_logs", lambda guild: None)
    msg = NS(guild=NS(), channel=NS(name=name), author=NS(bot=False), content="hello")
    assert not command_routing.public_chatter_allowed(msg)


def test_health_uses_observed_process_or_gateway_status():
    supervisor = NS(report=lambda: "Grimm: stopped - check logs")
    assert "stopped" in health.get_menu(NS(supervisor=supervisor))
    assert "100/100" not in health.get_menu(NS(supervisor=supervisor))
    assert "not ready" in health.get_menu(NS(is_ready=lambda: False))
    live = NS(is_ready=lambda: True, user=NS(display_name="Curse"), latency=0.073)
    assert "73 ms" in health.get_menu(live)
