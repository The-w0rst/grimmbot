"""Exercise actual scheduled gift loops and the private schedule store offline."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
import socketio
from discord.ext import tasks

from src import gift_schedule as gs


def test_claim_rolling_restart_and_guild_isolation(tmp_path):
    path = tmp_path / "gifts.sqlite3"
    store = gs.GiftSchedule(path)
    assert store.claim(1, "grimm-gift", now=10)
    # A new store (a restarted bot) remembers the original time.
    restarted = gs.GiftSchedule(path)
    assert not restarted.claim(1, "grimm-gift", now=100)
    assert restarted.claim(2, "grimm-gift", now=100)
    assert restarted.claim(1, "bloom-gift", now=100)
    assert not restarted.claim(1, "grimm-gift", now=10 + gs.DAY - 1)
    assert restarted.claim(1, "grimm-gift", now=10 + gs.DAY)
    # Downtime over several days awards one gift, not a backlog of gifts.
    assert restarted.claim(1, "grimm-gift", now=10 + 10 * gs.DAY)
    assert not restarted.claim(1, "grimm-gift", now=10 + 10 * gs.DAY)


def test_claim_is_atomic_even_with_multiple_running_instances(tmp_path):
    path = tmp_path / "gifts.sqlite3"

    def claim(_):
        return gs.GiftSchedule(path).claim(1, "grimm-gift", now=10)

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(20))) == 1


def test_noon_claim_and_daily_curse_expiry(tmp_path):
    store = gs.GiftSchedule(tmp_path / "gifts.sqlite3")
    noon = dt.datetime(2026, 12, 27, 12, tzinfo=dt.timezone.utc).timestamp()
    curse = (9, "QA member", "QA curse")
    assert not store.claim(1, "curse-gift", noon=True, now=noon - 1)
    assert store.claim(1, "curse-gift", noon=True, now=noon)
    assert not store.claim(1, "curse-gift", noon=True, now=noon + 1)
    assert store.claim(1, "daily-curse", noon=True, daily_curse=curse, now=noon + 3600)
    assert not store.claim(1, "daily-curse", noon=True, daily_curse=(8, "Other", "Other curse"), now=noon + 4000)
    restarted = gs.GiftSchedule(store.path)
    assert restarted.get(1, now=noon + 4000) == curse
    assert restarted.get(2, now=noon + 4000) is None
    assert restarted.get(1, now=noon + gs.DAY) is None
    assert restarted.claim(1, "daily-curse", noon=True, daily_curse=curse, now=noon + gs.DAY)


def member(member_id, roles=(), *, bot=False, top_role=1):
    return NS(id=member_id, display_name=f"QA {member_id}", bot=bot,
              top_role=top_role, roles=list(roles))


def role(name, **permissions):
    return NS(name=name, permissions=NS(**permissions))


def guild(guild_id, *, available=True):
    members = [
        member(10),
        member(11, [role("Staff")]),
        member(12, [role("Royalty")]),
        member(13, [role("Trusted", administrator=True)]),
        member(14, bot=True),
        member(15, top_role=9),
        member(16),
    ]
    # All six humans are eligible for text gifts; only ID 10 can receive a role effect.
    g = NS(id=guild_id, owner_id=16, me=NS(top_role=9), members=members, emojis=[])
    g.channel = NS(id=123, name="gooning", send=AsyncMock()) if available else None
    for m in members:
        m.guild = g
    return g


@pytest.mark.asyncio
async def test_registered_gift_callbacks_deliver_per_guild_once(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "DB_PATH", tmp_path / "gifts.sqlite3")
    monkeypatch.setattr(gs, "public_announcement_channel", lambda g: g.channel)
    monkeypatch.setattr(gs.random, "choice", lambda items: items[0])
    monkeypatch.setattr(gs, "_timestamp", lambda now=None: 133200.0 if now is None else now)
    monkeypatch.setattr(socketio.Client, "connect", lambda *a, **k: None)
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    from cogs.bloom_cog import BloomCog
    from cogs.grimm_cog import GrimmCog
    from cogs.curse_cog import CurseCog

    one, two, missing = guild(1), guild(2), guild(3, available=False)
    bot = NS(wait_until_ready=AsyncMock(), guilds=[one, two, missing])
    for cls in (GrimmCog, BloomCog, CurseCog):
        for g in [one, two]:
            g.channel.send.reset_mock()
        cog = cls(bot)
        # Use a harmless gift fixture to avoid the party interaction prompt.
        cog.gifts = [{"name": "a QA charm", "positive": True}]
        if cls is not CurseCog:
            cog.apply_positive_effect = AsyncMock()
            cog.user_interactions = {(1, 10): 5, (2, 10): 5}
        await cog.daily_gift.coro(cog)
        await cog.daily_gift.coro(cog)
        for g in [one, two]:
            g.channel.send.assert_awaited_once()
            assert g.members[0].display_name in g.channel.send.call_args.args[0]
        if cls is not CurseCog:
            assert [call.args[0] for call in cog.apply_positive_effect.await_args_list] == [one.members[0], two.members[0]]
        # Fresh instance after a process restart cannot gift again on same schedule.
        restarted = cls(bot)
        await restarted.daily_gift.coro(restarted)
        for g in [one, two]:
            g.channel.send.assert_awaited_once()
            rows = gs.GiftSchedule().collection(g.id, g.members[0].id, cls.__name__.replace("Cog", "").lower())
            assert len(rows) == 1 and rows[0][1] == "a QA charm" and rows[0][-1] == 1


@pytest.mark.asyncio
async def test_daily_curse_protection_expiry_and_admin_dryrun(monkeypatch, tmp_path):
    path = tmp_path / "gifts.sqlite3"
    monkeypatch.setattr(gs, "DB_PATH", path)
    noon = 133200.0  # 13:00 UTC on the second UNIX calendar day
    monkeypatch.setattr(gs, "_timestamp", lambda now=None: noon if now is None else now)
    monkeypatch.setattr(gs, "public_announcement_channel", lambda g: g.channel)
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    from cogs.curse_cog import CurseCog

    g = guild(1)
    # Shield/Blessing protection is independent of staff role and hierarchy.
    # Protect all human members so no daily curse may be claimed.
    for m in g.members:
        if not m.bot:
            m.roles.append(role("Bloom's Blessing"))
    bot = NS(wait_until_ready=AsyncMock(), guilds=[g])
    cog = CurseCog(bot)
    ctx = NS(guild=g, send=AsyncMock())
    await cog.giftpreview.callback(cog, ctx)
    assert "eligible members: 6" in ctx.send.call_args.args[0]
    assert "(eligible members: 0)" in ctx.send.call_args.args[0]
    assert "no gift sent" in ctx.send.call_args.args[0]
    g.channel.send.assert_not_awaited()
    assert not path.exists()
    await cog.pick_daily_cursed.coro(cog)
    assert not path.exists()
    g.members[0].roles = []
    await cog.pick_daily_cursed.coro(cog)
    assert "no nickname or role change" in g.channel.send.call_args.args[0]
    record = cog.daily_curses.get(g.id)
    assert record[0] == 10
    assert CurseCog(bot).daily_curses.get(g.id) == record
    await cog.pick_daily_cursed.coro(cog)
    g.channel.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_unavailable_server_and_uncertain_delivery_do_not_duplicate(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "DB_PATH", tmp_path / "gift.sqlite3")
    monkeypatch.setattr(gs, "public_announcement_channel", lambda g: g.channel)
    monkeypatch.setattr(gs.random, "choice", lambda items: items[0])
    monkeypatch.setattr(gs, "_timestamp", lambda now=None: 133200.0 if now is None else now)
    first, second, missing = guild(1), guild(2), guild(3, available=False)
    bot = NS(wait_until_ready=AsyncMock(), guilds=[first, second, missing])
    delivered = []

    async def deliver(g, channel, recipient):
        if g.id == 1:
            raise OSError("uncertain QA delivery")
        delivered.append((g.id, channel.id, recipient.id))

    await gs.run_gifts(bot, "grimm", deliver)
    assert delivered == [(2, 123, 10)]
    missing.channel = NS(id=456)
    # A failed/uncertain delivery is not repeated. A server lacking a channel
    # was not claimed and can receive its first gift once configured.
    await gs.run_gifts(bot, "grimm", deliver)
    assert delivered == [(2, 123, 10), (3, 456, 10)]


def test_gift_all_humans_and_safe_role_effects_distinct():
    g = guild(1)
    default = role("@everyone", mention_everyone=True)
    default.id = g.id
    for m in g.members:
        m.roles.append(default)
    assert [m.id for m in gs.eligible_members(g)] == [10, 11, 12, 13, 15, 16]
    assert [m.id for m in gs.eligible_role_effect_members(g)] == [10]
    default.permissions.manage_roles = True
    assert not gs.eligible_role_effect_members(g)
    assert len(gs.eligible_members(g)) == 6


@pytest.mark.asyncio
async def test_higher_role_recipient_gets_text_not_role_mutation(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "DB_PATH", tmp_path / "gifts.sqlite3")
    monkeypatch.setattr(gs, "public_announcement_channel", lambda g: g.channel)
    monkeypatch.setattr(gs, "_timestamp", lambda now=None: 133200.0 if now is None else now)
    monkeypatch.setattr(gs.random, "choice", lambda items: items[-1])
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    monkeypatch.setattr(socketio.Client, "connect", lambda *a, **k: None)
    from cogs.grimm_cog import GrimmCog
    from cogs.bloom_cog import BloomCog
    from cogs.curse_cog import CurseCog
    g = guild(1)
    owner = g.members[-1]
    owner.top_role = 99
    owner.add_roles = AsyncMock()
    owner.remove_roles = AsyncMock()
    g.create_role = AsyncMock()
    bot = NS(wait_until_ready=AsyncMock(), guilds=[g])
    for cls in (GrimmCog, BloomCog, CurseCog):
        g.channel.send.reset_mock()
        cog = cls(bot)
        cog.gifts = [{"name": "a QA charm", "positive": True}]
        if cls is not CurseCog:
            cog.user_interactions = {(g.id, owner.id): 5}
        await cog.daily_gift.coro(cog)
        g.channel.send.assert_awaited_once()
        assert owner.display_name in g.channel.send.call_args.args[0]
        owner.add_roles.assert_not_awaited()
        owner.remove_roles.assert_not_awaited()
        g.create_role.assert_not_awaited()


@pytest.mark.asyncio
async def test_daily_cosmetic_curse_can_choose_owner_without_mutations(monkeypatch, tmp_path):
    g = guild(1)
    owner = g.members[-1]
    owner.top_role = 99
    owner.edit = AsyncMock()
    owner.add_roles = AsyncMock()
    owner.remove_roles = AsyncMock()
    store = gs.GiftSchedule(tmp_path / "gifts.sqlite3")
    monkeypatch.setattr(gs, "public_announcement_channel", lambda g: g.channel)
    monkeypatch.setattr(gs, "_timestamp", lambda now=None: 133200.0 if now is None else now)
    monkeypatch.setattr(gs.random, "choice", lambda items: items[-1])
    bot = NS(wait_until_ready=AsyncMock(), guilds=[g])
    await gs.run_daily_curses(bot, lambda guild: "Sushi Tax", lambda member: False, schedule=store)
    assert store.get(g.id, now=133200.0)[0] == owner.id
    assert owner.display_name in g.channel.send.call_args.args[0]
    assert "no nickname or role change" in g.channel.send.call_args.args[0]
    owner.edit.assert_not_awaited()
    owner.add_roles.assert_not_awaited()
    owner.remove_roles.assert_not_awaited()
