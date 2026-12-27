from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.collection_cog import CollectionCog
from src.gift_schedule import GiftSchedule, DAY, choose_rarity


def test_atomic_award_and_restart_isolation(tmp_path):
    path = tmp_path / "gift.sqlite3"
    store = GiftSchedule(path)
    award = (10, "grimm", "bone charm", "rare", True)
    assert store.claim(1, "grimm-gift", award=award, now=100)
    fresh = GiftSchedule(path)
    assert not fresh.claim(1, "grimm-gift", award=award, now=101)
    assert fresh.collection(1, 10)[0][:4] == ("grimm", "bone charm", "rare", 1)
    assert fresh.collection(1, 10)[0][-1] == 1
    assert fresh.collection(2, 10) == []
    assert fresh.collection(1, 11) == []
    assert fresh.collection(1, 10, "bloom") == []
    assert fresh.claim(1, "grimm-gift", award=award, now=100 + DAY)
    assert fresh.collection(1, 10)[0][-1] == 2


def test_legacy_schedule_without_collection_and_no_retroactive_awards(tmp_path):
    store = GiftSchedule(tmp_path / "gift.sqlite3")
    assert store.collection(1, 10) == []
    assert not store.path.exists()
    assert store.claim(1, "grimm-gift", now=100)
    award = (10, "grimm", "bone charm", "rare", True)
    assert not store.claim(1, "grimm-gift", award=award, now=101)
    assert store.collection(1, 10) == []


def test_concurrent_claim_awards_exactly_one_collectible(tmp_path):
    path = tmp_path / "gift.sqlite3"

    def claim(_):
        return GiftSchedule(path).claim(
            1, "grimm-gift", award=(10, "grimm", "charm", "common", True), now=100
        )
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(20))) == 1
    assert GiftSchedule(path).collection(1, 10)[0][-1] == 1


@pytest.mark.parametrize("draw,rarity", [
    (0, "common"), (0.699, "common"), (0.70, "rare"), (0.949, "rare"), (0.95, "legendary"),
])
def test_rarity_boundaries(monkeypatch, draw, rarity):
    monkeypatch.setattr("src.gift_schedule.random.random", lambda: draw)
    assert choose_rarity() == rarity


@pytest.mark.asyncio
async def test_collection_command_scopes_filter_and_pages(tmp_path):
    store = GiftSchedule(tmp_path / "gift.sqlite3")
    for idx in range(13):
        award = (10, "grimm", f"loot {idx:02}", "common", True)
        assert store.claim(1, "grimm-gift", award=award, now=100 + idx * DAY)
    assert store.claim(1, "bloom-gift", award=(11, "bloom", "private other", "common", True), now=100)
    ctx = NS(guild=NS(id=1), channel=NS(name="bot-playground"), author=NS(id=10), send=AsyncMock())
    cog = CollectionCog(None, store)
    await cog.collection.callback(cog, ctx, "grimm", 2)
    text = ctx.send.await_args.args[0]
    assert "page 2/2" in text and "loot 12" in text and "private other" not in text
    await cog.collection.callback(cog, ctx, "bloom")
    assert "No collectible gifts" in ctx.send.await_args.args[0]
    ctx.channel.name = "non-gooning"
    await cog.collection.callback(cog, ctx, "all")
    assert "Bot Playground or Gooning" in ctx.send.await_args.args[0]


def test_trades_require_consent_and_move_both_items_once(tmp_path):
    store = GiftSchedule(tmp_path / "gift.sqlite3")
    assert store.claim(1, "grimm-gift", award=(10, "grimm", "charm", "rare", True), now=10)
    assert store.claim(1, "bloom-gift", award=(11, "bloom", "flower", "common", True), now=10)
    one = store.collection(1, 10)[0][-2]
    two = store.collection(1, 11)[0][-2]
    token, _, _ = store.offer_trade(1, 10, 11, one, two, now=11)
    assert store.collection(1, 10)[0][-2] == one
    assert store.resolve_trade(1, 10, token, "accept", now=12) == "unavailable"
    assert store.resolve_trade(2, 11, token, "accept", now=12) == "unavailable"
    assert store.resolve_trade(1, 11, token, "accept", now=12) == "accepted"
    assert store.resolve_trade(1, 11, token, "accept", now=13) == "accepted"
    assert store.collection(1, 10)[0][-2] == two and store.collection(1, 11)[0][-2] == one
    assert store.offer_trade(1, 10, 11, one, two, now=14) is None


def test_expired_or_declined_trade_never_moves_items(tmp_path):
    store = GiftSchedule(tmp_path / "gift.sqlite3")
    assert store.claim(1, "grimm-gift", award=(10, "grimm", "charm", "rare", True), now=10)
    assert store.claim(1, "bloom-gift", award=(11, "bloom", "flower", "common", True), now=10)
    one = store.collection(1, 10)[0][-2]
    two = store.collection(1, 11)[0][-2]
    token, _, _ = store.offer_trade(1, 10, 11, one, two, now=11)
    assert store.resolve_trade(1, 11, token, "accept", now=11 + DAY) == "expired"
    token, _, _ = store.offer_trade(1, 10, 11, one, two, now=12 + DAY)
    assert store.resolve_trade(1, 11, token, "decline", now=13 + DAY) == "declined"
    assert store.collection(1, 10)[0][-2] == one and store.collection(1, 11)[0][-2] == two


def test_campaign_trophy_is_awarded_once_and_retry_after_trade_does_not_duplicate(tmp_path):
    store = GiftSchedule(tmp_path / "gift.sqlite3")
    assert store.award_campaign(1, 10, "qa-boss-one", "Clockwork trophy", "legendary")
    assert store.award_campaign(1, 10, "qa-boss-one", "Clockwork trophy", "legendary")
    assert store.claim(1, "bloom-gift", award=(11, "bloom", "flower", "common", True), now=100)
    trophy = store.collection(1, 10, "cyber")[0][-2]
    other = store.collection(1, 11)[0][-2]
    token, _, _ = store.offer_trade(1, 10, 11, trophy, other, now=101)
    assert store.resolve_trade(1, 11, token, "accept", now=102) == "accepted"
    assert store.award_campaign(1, 10, "qa-boss-one", "Clockwork trophy", "legendary")
    assert not store.collection(1, 10, "cyber")
    assert store.collection(1, 11, "cyber")[0][-1] == 1
    with pytest.raises(ValueError):
        store.award_campaign(1, 10, "qa-boss-one", "Different", "legendary")
