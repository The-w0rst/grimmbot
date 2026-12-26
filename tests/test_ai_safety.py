from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock
import socket

import pytest

from src import ai_budget, ai_client, safe_fetch
from src import dj_preferences
import usage_monitor


@pytest.fixture
def budget(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_budget, "DB_PATH", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(ai_budget, "PAUSE_PATH", tmp_path / "paused")
    return replace(
        ai_budget.Limits(), daily_requests=5, daily_tokens=50000,
        estimated_daily_usd=Decimal("100"), user_minute=2, guild_minute=100, key_minute=100,
        guild_daily_tokens=50000, key_daily_tokens=50000,
    )


MESSAGES = [{"role": "user", "content": "hello"}]


def context(user, guild=1):
    return NS(author=NS(id=user), guild=NS(id=guild))


def test_rate_limit_applies_across_api_keys(budget):
    now = 1760000000
    for key in ("test-key-1", "test-key-2"):
        ai_budget.reserve(key, MESSAGES, 100, context(1), budget, now)
    with pytest.raises(ai_budget.BudgetExceeded, match="one-minute"):
        ai_budget.reserve("test-key-3", MESSAGES, 100, context(1), budget, now)
    assert ai_budget.totals(now=now)[0] == 2


def test_concurrent_daily_limit_single_shared_db(budget):
    now = 1760000000

    def attempt(i):
        try:
            ai_budget.reserve(f"fake-key-{i}", MESSAGES, 100, context(i), budget, now)
            return True
        except ai_budget.BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(10)))
    assert sum(results) == 5
    assert ai_budget.totals(now=now)[0] == 5
    assert b"fake-key-" not in ai_budget.DB_PATH.read_bytes()


def test_budget_alerts_deduplicate_and_pause_blocks(budget):
    now = 1760000000
    limits = replace(budget, daily_requests=20, daily_tokens=500, guild_daily_tokens=500)
    row, _ = ai_budget.reserve("fake", MESSAGES, 200, context(1), limits, now)
    ai_budget.settle(row, 410)
    first = ai_budget.alert_messages(1, limits, now)
    assert {scope for scope, _ in first} == {"global", "1"}
    assert ai_budget.alert_messages(1, limits, now) == []
    ai_budget.set_paused(True)
    with pytest.raises(ai_budget.BudgetExceeded, match="paused"):
        ai_budget.reserve("fake", MESSAGES, 100, context(2), budget, now)
    ai_budget.set_paused(False)


def test_limiter_fails_closed_when_database_missing(budget, tmp_path, monkeypatch):
    path = tmp_path / "not-a-directory"
    path.write_text("file")
    monkeypatch.setattr(ai_budget, "DB_PATH", path / "usage.sqlite")
    with pytest.raises(ai_budget.BudgetExceeded, match="could not verify"):
        ai_budget.reserve("fake", MESSAGES, 100, context(1), budget)


@pytest.mark.asyncio
async def test_sdk_never_invoked_when_paused(budget, monkeypatch):
    api = MagicMock()
    monkeypatch.setattr(ai_client.openai, "AsyncOpenAI", api)
    ai_budget.set_paused(True)
    with pytest.raises(ai_budget.BudgetExceeded, match="paused"):
        await ai_client.chat_completion("fake", messages=MESSAGES, model="test", max_tokens=50, temperature=0.5)
    api.assert_not_called()


@pytest.mark.asyncio
async def test_single_request_no_tools_and_no_sdk_retries(budget, monkeypatch):
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=NS(usage=NS(total_tokens=42)))
    client.close = AsyncMock()
    constructor = MagicMock(return_value=client)
    monkeypatch.setattr(ai_client.openai, "AsyncOpenAI", constructor)
    await ai_client.chat_completion("fake", messages=MESSAGES, model="test", max_tokens=999, temperature=0.5)
    assert constructor.call_args.kwargs["max_retries"] == 0
    assert "tools" not in client.chat.completions.create.call_args.kwargs
    assert client.chat.completions.create.call_args.kwargs["max_tokens"] == 200
    assert ai_budget.totals()[1] == 42


def test_watchdog_detects_account_spike_and_cost_anomaly():
    hour = 1760000000 // 3600 * 3600
    day = hour // 86400 * 86400
    usage = [
        {"start_time": hour - i * 86400, "results": [{"input_tokens": 100, "output_tokens": 20}]}
        for i in range(1, 8)
    ]
    usage.append({"start_time": hour, "results": [
        {"input_tokens": 20000, "output_tokens": 100, "api_key_id": "key-id", "project_id": "project"}
    ]})
    costs = [
        {"start_time": day, "results": [{"amount": {"currency": "usd", "value": 7}}]},
        *[{"start_time": day-i*86400, "results": [{"amount": {"currency": "usd", "value": 1}}]}
          for i in range(1, 8)],
    ]
    alerts = usage_monitor.anomalies(usage, costs, hour + 5)
    assert len(alerts) == 2
    assert "key-id" in alerts[0][1]


def test_watchdog_dedup_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(usage_monitor, "STATE", tmp_path / "monitor.json")
    assert usage_monitor.claim_alert("tokens-1")
    assert not usage_monitor.claim_alert("tokens-1")


def test_unsafe_url_rejected_before_connection(monkeypatch):
    lookup = MagicMock(side_effect=AssertionError("DNS lookup"))
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    for url in ("http://cdn.discordapp.com/a", "https://127.0.0.1", "https://cdn.discordapp.com.evil.example",
                "https://evil:password@cdn.discordapp.com", "https://cdn.discordapp.com:444"):
        with pytest.raises(ValueError):
            safe_fetch.validate_url(url, {"cdn.discordapp.com"})
    lookup.assert_not_called()


def test_local_music_disallows_remote_or_traversal(tmp_path):
    (tmp_path / "track.wav").touch()
    assert dj_preferences.resolve_track("track", tmp_path) == tmp_path / "track.wav"
    for query in ("https://example.com/track", "../track.wav", "/etc/passwd"):
        assert dj_preferences.resolve_track(query, tmp_path) is None
