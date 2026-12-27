"""Exercise the thirty-member-collectible campaign catalog and every unlock."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src import campaign, gift_schedule
from src.campaign_progression import BOSSES, CHAPTER_COLLECTIBLES, GEAR, catalog_entries


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


def create(store, member=100, guild=1):
    store.apply(guild, 10, member, "create", "solo", "")


def rows(store, guild=1):
    return store.load(guild, 10)["reward_outbox"]


def awards(store, chapter=0, guild=1):
    selected = {item.name for item in CHAPTER_COLLECTIBLES[chapter].values()}
    selected.update(BOSSES[chapter][1:])
    return {(row["item"], row["member_id"]) for row in rows(store, guild) if row["item"] in selected}


def test_catalog_has_30_distinct_collectibles_separate_from_equipment():
    entries = [row for chapter in range(5) for row in catalog_entries(chapter)]
    assert len(entries) == len({item for item, _, _ in entries}) == 30
    assert len(GEAR) >= 9 and not {item for item, _, _ in entries} & {gear.label for gear in GEAR.values()}
    assert {rarity for _, rarity, _ in entries} == {"common", "rare", "legendary"}
    assert all(unlock for _, _, unlock in entries)


def test_concurrent_scout_awards_on_explore_once_per_member_and_chapter(tmp_path):
    path = tmp_path / "campaign.sqlite3"
    store = campaign.CampaignStore(path, High())
    create(store)
    create(store, 200)
    scout = CHAPTER_COLLECTIBLES[0]["scout"].name
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda _: campaign.CampaignStore(path, High()).apply(1, 10, 100, "explore", "market visit"), range(10)))
    reopened = campaign.CampaignStore(path, High())
    reopened.apply(1, 10, 200, "explore", "market visit")
    assert awards(reopened) == {(scout, "100"), (scout, "200")}
    assert len(rows(reopened)) == 2
    create(reopened, guild=2)
    reopened.apply(2, 10, 100, "explore", "market visit")
    assert awards(reopened, guild=2) == {(scout, "100")}
    assert rows(reopened, 1)[0]["event_id"] != rows(reopened, 2)[0]["event_id"]


def test_branch_completion_requires_contributors_and_combat_reward_is_once(tmp_path):
    store = campaign.CampaignStore(tmp_path / "campaign.sqlite3", High())
    for member in (100, 200, 300):
        create(store, member)
    items = CHAPTER_COLLECTIBLES[0]
    store.apply(1, 10, 100, "choose", "community")
    store.apply(1, 10, 100, "explore", "clinic")
    store.apply(1, 10, 100, "act", "medicine", "restore clinic")
    store.apply(1, 10, 200, "fight")
    assert store.load(1, 10)["encounter"]["boss"]
    store.apply(1, 10, 200, "pause")
    store.apply(1, 10, 300, "fight")
    assert store.load(1, 10)["chapter"] == 1
    assert awards(store) == {
        (items["scout"].name, "100"),
        (items["objective"].name, "100"),
        (items["route"].name, "100"),
        (items["route"].name, "300"),
        (items["combat"].name, "300"),
        (BOSSES[0][1], "300"),
        (BOSSES[0][2], "300"),
    }


def test_ordinary_proxy_and_boss_cannot_duplicate_combat_souvenir(tmp_path):
    store = campaign.CampaignStore(tmp_path / "campaign.sqlite3", High())
    create(store)
    store.apply(1, 10, 100, "choose", "broker")
    for _ in range(6):
        store.apply(1, 10, 100, "fight")
        if store.load(1, 10)["chapter"] == 1:
            break
    items = CHAPTER_COLLECTIBLES[0]
    assert store.load(1, 10)["chapter"] == 1
    assert awards(store) == {
        (items["combat"].name, "100"), (items["route"].name, "100"),
        (BOSSES[0][1], "100"), (BOSSES[0][2], "100"),
    }
    assert len(rows(store)) == 4


def test_failed_checks_retreat_and_classic_route_do_not_award_unearned_collectibles(tmp_path):
    store = campaign.CampaignStore(tmp_path / "campaign.sqlite3", Low())
    create(store)
    store.apply(1, 10, 100, "act", "combat", "try relay")
    for _ in range(30):
        store.apply(1, 10, 100, "fight")
        if store.load(1, 10)["losses"]:
            break
    assert store.load(1, 10)["losses"] == 1 and rows(store) == []
    store.rng = High()
    for _ in range(2):
        store.apply(1, 10, 100, "act", "combat", "repair relay")
    assert [row["item"] for row in rows(store)] == [CHAPTER_COLLECTIBLES[0]["objective"].name]


@pytest.mark.asyncio
async def test_actual_catalog_and_solo_full_30_collection_without_api(tmp_path, monkeypatch):
    path = tmp_path / "collection.sqlite3"
    monkeypatch.setattr(gift_schedule, "DB_PATH", path)
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    complete = AsyncMock(side_effect=AssertionError("No API"))
    monkeypatch.setattr(mod, "chat_completion", complete)
    store = campaign.CampaignStore(tmp_path / "campaign.sqlite3", High())
    channel = NS(id=10, name="neon-goon-city")
    ctx = NS(author=NS(id=100), channel=channel, guild=NS(id=1), send=AsyncMock())
    monkeypatch.setattr(mod, "configured_text_channel", lambda *args: channel)
    cog = mod.CyberpunkCampaignCog(NS(), store)
    assert await cog.cog_check(ctx)
    await cog.cyber_catalog.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    assert len(pages) <= 3 and all(len(page) <= 1900 for page in pages)
    names = {name for index in range(5) for name, _, _ in catalog_entries(index)}
    assert all(name in "\n".join(pages) for name in names)
    ctx.send.reset_mock()
    await cog.cyber_catalog.callback(cog, ctx, 3)
    assert ctx.send.await_count == 1
    assert CHAPTER_COLLECTIBLES[2]["scout"].name in ctx.send.call_args.args[0]
    assert CHAPTER_COLLECTIBLES[0]["scout"].name not in ctx.send.call_args.args[0]

    await cog.cyber_start.callback(cog, ctx)
    await cog.cyber_create.callback(cog, ctx, "solo")
    for index, route in enumerate(("community", "witness", "liberate", "rescue", "accord")):
        await cog.cyber_choose.callback(cog, ctx, route)
        await cog.cyber_explore.callback(cog, ctx)
        await cog.cyber_explore.callback(cog, ctx)
        await cog.cyber_rest.callback(cog, ctx)
        await cog.cyber_act.callback(cog, ctx, "combat", action="solve this chapter's objective")
        for _ in range(10):
            state = store.load(1, 10)
            if state["chapter"] > index:
                break
            current = state["players"]["100"]
            if current["hp"] <= 6 and current["inventory"].get("medkit"):
                await cog.cyber_heal.callback(cog, ctx)
            else:
                await cog.cyber_fight.callback(cog, ctx)
        assert store.load(1, 10)["chapter"] == index + 1
        cog = mod.CyberpunkCampaignCog(NS(), campaign.CampaignStore(store.path, High()))
    items = gift_schedule.GiftSchedule(path).collection(1, 100, "cyber")
    assert len(items) == 30 and sum(item[-1] for item in items) == 30
    assert {item[1] for item in items} == names
    assert all(row["delivered"] for row in rows(store)) and len(rows(store)) == 30
    await cog.cyber_status.callback(cog, ctx)
    assert gift_schedule.GiftSchedule(path).collection(1, 100, "cyber") == items
    complete.assert_not_called()
