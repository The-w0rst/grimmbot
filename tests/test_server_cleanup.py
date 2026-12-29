from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import sqlite3

import discord
import pytest

from cogs import server_cleanup_cog as mod
from src.campaign import CampaignStore

NOW = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)


def http_error(status=403):
    response = NS(status=status, reason="test")
    return discord.NotFound(response, "missing") if status == 404 else discord.HTTPException(response, "denied")


class Channel:
    def __init__(self, guild, id_, name, allowed=True, kind=discord.ChannelType.text):
        self.guild, self.id, self.name, self.type = guild, id_, name, kind
        self.allowed = allowed
        self.messages = {}
        self.bulk = []
        self.deleted = []
        self.history_calls = 0
        self.history_fail = False
        self.fetch_calls = []
        self.bulk_fail = False

    def permissions_for(self, member):
        return NS(view_channel=self.allowed, read_message_history=self.allowed, manage_messages=self.allowed)

    def add(self, index, *, age=1, pinned=False, kind=discord.MessageType.default, thread=False,
            author=None, content="old test chat"):
        mid = discord.utils.time_snowflake(NOW - timedelta(days=age)) + index
        message = NS(id=mid, channel=self, pinned=pinned, type=kind, edited_at=None,
                     author=NS(id=author if author is not None else 88), content=content,
                     flags=NS(has_thread=thread, crossposted=False, is_crossposted=False))

        async def delete():
            self.deleted.append(mid)
            self.messages.pop(mid)

        message.delete = AsyncMock(side_effect=delete)
        self.messages[mid] = message
        return message

    async def history(self, *, limit, before=None, after=None):
        self.history_calls += 1
        if self.history_fail:
            raise http_error()
        eligible = [message for message in self.messages.values()
                    if (before is None or message.id < before.id) and (after is None or message.id > after.id)]
        for message in sorted(eligible, key=lambda m: m.id, reverse=True)[:limit]:
            yield message

    async def fetch_message(self, id_):
        self.fetch_calls.append(id_)
        if id_ not in self.messages:
            raise http_error(404)
        return self.messages[id_]

    async def delete_messages(self, messages):
        if self.bulk_fail:
            raise http_error()
        assert len(messages) <= 100
        assert all(NOW - discord.utils.snowflake_time(msg.id) < timedelta(days=14) for msg in messages)
        self.bulk.append(tuple(msg.id for msg in messages))
        for msg in messages:
            self.deleted.append(msg.id)
            self.messages.pop(msg.id)


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    g = NS(id=1, owner_id=99, me=NS(id=77), text_channels=[])
    logs, welcome, chat, blocked, news = (
        Channel(g, 10, "renamed-logs"), Channel(g, 11, "renamed-welcome"), Channel(g, 12, "chat"),
        Channel(g, 13, "blocked", False), Channel(g, 14, "news", kind=discord.ChannelType.news),
    )
    g.text_channels = [logs, welcome, chat, blocked, news]
    g.system_channel = welcome
    g.get_channel = lambda id_: next((c for c in g.text_channels if c.id == id_), None)
    monkeypatch.setattr(mod, "read_state", lambda: {"1": {"channels": {"bot-logs": 10, "welcome": 11}}})
    monkeypatch.setattr(mod, "configured_text_channel", lambda guild, key, fallback: (
        guild.get_channel(10 if key == "bot-logs" else 11)
    ))
    monkeypatch.setattr(mod, "private_logs", lambda guild: guild.get_channel(10))
    audited = []
    monkeypatch.setattr(mod, "audit_action", lambda event, guild, **kw: audited.append((event, guild, kw)) or True)
    ctx = NS(guild=g, channel=logs, author=NS(id=99, bot=False), send=AsyncMock())
    clock = NS(value=100)
    cog = mod.ServerCleanupCog(NS(), signup_db=tmp_path / "signups.sqlite3", picker_db=tmp_path / "picker.sqlite3",
                               campaign_db=tmp_path / "campaigns.sqlite3", clock=lambda: clock.value,
                               utcnow=lambda: NOW)
    return NS(guild=g, logs=logs, welcome=welcome, chat=chat, blocked=blocked, news=news, ctx=ctx,
              clock=clock, cog=cog, audited=audited)


async def preview(f, mode="text"):
    await f.cog.preview.callback(f.cog, f.ctx, mode)
    return f.cog.pending.get(f.guild.id)


async def apply(f, code):
    await f.cog.apply.callback(f.cog, f.ctx, code)


def bind_picker(f, message):
    with sqlite3.connect(f.cog.picker_db) as db:
        db.execute("CREATE TABLE onboarding_picker(guild_id INTEGER PRIMARY KEY, channel_id INTEGER, message_id INTEGER)")
        db.execute("INSERT INTO onboarding_picker VALUES (?, ?, ?)", (f.guild.id, message.channel.id, message.id))


def bind_signup(f, message):
    with sqlite3.connect(f.cog.signup_db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reaction_roles(guild_id INTEGER, channel_id INTEGER, message_id INTEGER)")
        db.execute("INSERT INTO reaction_roles VALUES (?, ?, ?)", (f.guild.id, message.channel.id, message.id))


@pytest.mark.asyncio
async def test_exact_preview_keeps_protected_and_new_messages(fixture):
    f = fixture
    log = f.logs.add(1)
    chooser = f.welcome.add(2)
    greet = f.welcome.add(3)
    bind_picker(f, chooser)
    pin = f.chat.add(4, pinned=True)
    signup = f.chat.add(5)
    bind_signup(f, signup)
    young = f.chat.add(6)
    old = f.chat.add(7, age=20)
    thread = f.chat.add(8, thread=True)
    system = f.chat.add(9, kind=discord.MessageType.new_member)
    denied = f.blocked.add(10)
    news = f.news.add(11)
    selection = await preview(f)
    assert selection is not None
    selected = {item.id for plan in selection.channels for item in plan.messages}
    assert selected == {greet.id, young.id, old.id}
    assert not f.chat.deleted and not f.welcome.deleted and not f.audited
    assert "Total: 3 messages, including 1 older" in f.ctx.send.call_args.args[0]
    new = f.chat.add(12, age=0)
    await apply(f, selection.code)
    assert set(f.chat.deleted) == {young.id, old.id}
    assert f.welcome.deleted == [greet.id]
    assert old.delete.await_count == 1 and young.delete.await_count == 0
    for item in (log, chooser, pin, signup, thread, system, denied, news, new):
        assert item.id in item.channel.messages
    from src import cleanup_receipts
    assert cleanup_receipts.consume(f.cog.bot, f.guild.id, f.chat.id, young.id)
    assert cleanup_receipts.consume(f.cog.bot, f.guild.id, f.chat.id, old.id)
    assert cleanup_receipts.consume(f.cog.bot, f.guild.id, f.welcome.id, greet.id)
    assert not cleanup_receipts.consume(f.cog.bot, f.guild.id, f.chat.id, pin.id)
    assert f.audited[0][2]["count"] == 3
    assert all(set(row[2]) == {"actor_id", "count"} for row in f.audited)
    await apply(f, selection.code)
    assert "No matching" in f.ctx.send.call_args.args[0] and len(f.chat.deleted) == 2


@pytest.mark.asyncio
async def test_owner_bot_logs_binding_and_expiry(fixture):
    f = fixture
    f.chat.add(1)
    f.ctx.author.id = 123
    assert await preview(f) is None
    f.ctx.author.id = 99
    f.ctx.channel = f.chat
    assert await preview(f) is None
    f.ctx.channel = f.logs
    selection = await preview(f)
    f.ctx.author.id = 123
    await apply(f, selection.code)
    f.ctx.author.id = 99
    f.ctx.channel = f.chat
    await apply(f, selection.code)
    f.ctx.channel = f.logs
    # Guild ID drift cannot reuse another guild's confirmation.
    f.guild.id = 2
    await apply(f, selection.code)
    f.guild.id = 1
    assert not f.chat.deleted and f.cog.pending[1] == selection
    f.clock.value += mod.TTL
    await apply(f, selection.code)
    assert not f.chat.deleted and "No matching" in f.ctx.send.call_args.args[0]
    f.ctx.guild = None
    await apply(f, selection.code)
    assert not f.chat.deleted


@pytest.mark.asyncio
async def test_drift_and_missing_picker_fail_closed(fixture):
    f = fixture
    greet = f.welcome.add(1)
    pinned = f.chat.add(2)
    edited = f.chat.add(3)
    vanished = f.chat.add(4)
    newly_signup = f.chat.add(5)
    recent = f.chat.add(6)
    selection = await preview(f)
    assert greet.id not in {row.id for plan in selection.channels for row in plan.messages}
    pinned.pinned = True
    edited.edited_at = NOW
    f.chat.messages.pop(vanished.id)
    bind_signup(f, newly_signup)
    await apply(f, selection.code)
    assert f.chat.deleted == [recent.id]
    assert "1 deleted, 4 skipped, 0 failed" in f.ctx.send.call_args.args[0]
    assert greet.id in f.welcome.messages


@pytest.mark.asyncio
async def test_partial_failure_cap_and_permission_change(fixture, monkeypatch):
    f = fixture
    monkeypatch.setattr(mod, "PER_CHANNEL", 3)
    monkeypatch.setattr(mod, "OLD_PER_CHANNEL", 1)
    for i in range(10):
        f.chat.add(i)
    f.blocked.allowed = True
    f.blocked.add(33, age=20)
    f.blocked.add(34, age=21)
    selection = await preview(f)
    assert sum(len(plan.messages) for plan in selection.channels) == 4
    assert "more history may remain" in f.ctx.send.call_args.args[0]
    f.chat.allowed = False
    await apply(f, selection.code)
    assert not f.chat.deleted and len(f.blocked.deleted) == 1
    assert "1 deleted, 3 skipped" in f.ctx.send.call_args.args[0]
    f.chat.allowed = True
    f.chat.bulk_fail = True
    selection = await preview(f)
    await apply(f, selection.code)
    assert not f.chat.deleted
    assert "3 failed" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_campaign_requires_explicit_opt_in_and_stale_snapshot_aborts(fixture):
    f = fixture
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, 22, 55, "create", "solo", "test")
    store.apply(2, 22, 66, "create", "solo", "other")
    f.chat.add(1)
    selected = await preview(f)
    assert selected.campaign is None
    await apply(f, selected.code)
    assert store.load(1, 22)["players"]["55"]["class"] == "Solo"
    test_message = f.chat.add(2)
    selected = await preview(f, "campaign")
    assert len(selected.campaign) == 1
    assert "Campaign reset requested" in f.ctx.send.call_args.args[0]
    store.apply(1, 22, 55, "explore")
    await apply(f, selected.code)
    assert test_message.id in f.chat.messages and "Nothing deleted" in f.ctx.send.call_args.args[0]
    selected = await preview(f, "campaign")
    await apply(f, selected.code)
    assert store.load(1, 22) is None
    assert store.load(2, 22)["players"]["66"]["class"] == "Solo"
    assert "1 campaign save(s) archived and reset" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_campaign_reset_not_performed_on_partial_text_failure(fixture):
    f = fixture
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, 33, 55, "create", "solo", "test")
    f.chat.add(1)
    selected = await preview(f, "campaign")
    f.chat.bulk_fail = True
    await apply(f, selected.code)
    assert store.load(1, 33) is not None
    assert "Campaign saves left untouched" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_campaign_only_scope_and_hall_protection(fixture, monkeypatch):
    from test_campaign_archive import _complete
    f = fixture
    f.chat.name = "neon-goon-city"
    hall = Channel(f.guild, 15, "neon-hall-of-heroes")
    other = Channel(f.guild, 16, "unrelated")
    renamed_hall = Channel(f.guild, 17, "renamed-history")
    f.guild.text_channels += [hall, other, renamed_hall]
    mapping = {"1": {"channels": {"bot-logs": 10, "welcome": 11, "campaign": 12, "campaign-log": 17}}}
    monkeypatch.setattr(mod, "read_state", lambda: mapping)
    store = CampaignStore(f.cog.campaign_db)
    _complete(store, 1, 12)
    _complete(store, 1, 16)
    _complete(store, 2, 12)
    play = f.chat.add(1)
    pin = f.chat.add(2, pinned=True)
    h = hall.add(3)
    rh = renamed_hall.add(4)
    unrelated = other.add(5)
    selected = await preview(f, "campaign-only")
    assert selected.campaign_channel_id == 12 and len(selected.campaign) == 1
    assert [plan.id for plan in selected.channels] == [12]
    assert hall.history_calls == other.history_calls == renamed_hall.history_calls == 0
    assert not f.chat.deleted and "Campaign-only" in f.ctx.send.call_args.args[0]
    await apply(f, selected.code)
    assert f.chat.deleted == [play.id] and pin.id in f.chat.messages
    assert all(m.id in m.channel.messages for m in (h, rh, unrelated))
    assert store.load(1, 12) is None and store.load(1, 16) and store.load(2, 12)
    # Normal whole-server text cleanup still preserves both mapped and named Hall.
    selected = await preview(f)
    assert not any(plan.id in {hall.id, renamed_hall.id} for plan in selected.channels)
    await apply(f, selected.code)
    assert h.id in hall.messages and rh.id in renamed_hall.messages


@pytest.mark.asyncio
async def test_campaign_only_requires_completed_and_unchanged_mapping(fixture, monkeypatch):
    from test_campaign_archive import _complete
    f = fixture
    f.chat.name = "neon-goon-city"
    mapping = {"1": {"channels": {"bot-logs": 10, "welcome": 11, "campaign": 12}}}
    monkeypatch.setattr(mod, "read_state", lambda: mapping)
    f.chat.add(1)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, 12, 100, "start")
    selected = await preview(f, "campaign-only")
    assert selected is None and "must be completed" in f.ctx.send.call_args.args[0]
    store.apply(1, 12, 100, "create", "solo", "test")
    import sqlite3
    with sqlite3.connect(store.path) as conn:
        conn.execute("DELETE FROM campaigns WHERE guild='1' AND channel='12'")
    _complete(store, 1, 12)
    selected = await preview(f, "campaign-only")
    mapping["1"]["channels"]["campaign"] = 13
    await apply(f, selected.code)
    assert not f.chat.deleted and store.load(1, 12) and "Nothing deleted" in f.ctx.send.call_args.args[0]
    mapping["1"]["channels"]["campaign"] = 12
    selected = await preview(f, "campaign-only")
    f.chat.bulk_fail = True
    await apply(f, selected.code)
    assert store.load(1, 12) and "Campaign saves left untouched" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_dense_recent_batches_use_history_and_single_progress_message(fixture):
    f = fixture
    approved = {f.chat.add(i).id for i in range(240)}
    selection = await preview(f)
    before = f.chat.history_calls
    f.ctx.send.reset_mock()
    progress = NS(edit=AsyncMock())
    f.ctx.send.return_value = progress
    # A newer message after preview must not be fetched into the deletion set.
    unselected = f.chat.add(241, age=0)
    await apply(f, selection.code)
    assert set(f.chat.deleted) == approved
    assert unselected.id in f.chat.messages
    assert not f.chat.fetch_calls
    assert f.chat.history_calls - before == 3
    assert list(map(len, f.chat.bulk)) == [100, 100, 40]
    # A single progress post is edited, followed by the ordinary final report.
    assert f.ctx.send.await_count == 2
    assert "0% (0/240)" in f.ctx.send.call_args_list[0].args[0]
    updates = [call.kwargs["content"] for call in progress.edit.call_args_list]
    assert any("(100/240)" in content for content in updates)
    assert "100% (240/240)" in updates[-1]
    assert "Remaining: 0" in updates[-1]
    assert "240 deleted, 0 skipped, 0 failed" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_sparse_pages_fallback_only_to_exact_selected_ids(fixture):
    f = fixture
    young = f.chat.add(201)
    sparse = f.chat.add(1)
    for i in range(2, 201):
        f.chat.add(i, pinned=True)
    selection = await preview(f)
    assert {row.id for plan in selection.channels for row in plan.messages} == {young.id, sparse.id}
    await apply(f, selection.code)
    assert set(f.chat.deleted) == {young.id, sparse.id}
    assert f.chat.fetch_calls == [sparse.id]
    assert len(f.chat.messages) == 199


@pytest.mark.asyncio
async def test_page_failure_preserves_selection_and_campaign(fixture):
    f = fixture
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, 22, 55, "create", "solo", "test")
    recent = f.chat.add(1)
    selection = await preview(f, "campaign")
    f.chat.history_fail = True
    await apply(f, selection.code)
    assert not f.chat.deleted and recent.id in f.chat.messages
    assert not f.chat.fetch_calls
    assert store.load(1, 22) is not None
    assert "0 deleted, 0 skipped, 1 failed" in f.ctx.send.call_args.args[0]
    assert "Campaign saves left untouched" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_progress_edit_failure_does_not_compromise_cleanup(fixture):
    f = fixture
    msg = f.chat.add(1)
    selection = await preview(f)
    f.ctx.send.return_value = NS(edit=AsyncMock(side_effect=http_error()))
    await apply(f, selection.code)
    assert f.chat.deleted == [msg.id]
    assert "1 deleted, 0 skipped, 0 failed" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_new_signup_after_history_fetch_is_excluded(fixture, monkeypatch):
    f = fixture
    msg = f.chat.add(1)
    normal = f.chat.add(2)
    selection = await preview(f)
    original = f.cog._recent_page

    async def page(*args):
        messages = await original(*args)
        bind_signup(f, msg)
        return messages

    monkeypatch.setattr(f.cog, "_recent_page", page)
    await apply(f, selection.code)
    assert f.chat.deleted == [normal.id]
    assert msg.id in f.chat.messages
    assert "1 deleted, 1 skipped, 0 failed" in f.ctx.send.call_args.args[0]


def hard_reset_fixture(f, monkeypatch):
    f.chat.name = "gooning"
    f.blocked.allowed = True
    f.blocked.name = "non-gooning"
    hall = Channel(f.guild, 15, "neon-hall-of-heroes")
    playground = Channel(f.guild, 16, "bot-playground")
    city = Channel(f.guild, 17, "neon-goon-city")
    f.guild.text_channels += [hall, playground, city]
    mapping = {"1": {"channels": {
        "bot-logs": 10, "welcome": 11, "campaign-log": 15, "campaign": 17, "bot-playground": 16,
    }}}
    monkeypatch.setattr(mod, "read_state", lambda: mapping)
    return hall, playground, city, mapping


@pytest.mark.asyncio
async def test_hard_reset_clears_test_text_and_exact_own_posts_preserving_welcome(fixture, monkeypatch):
    f = fixture
    hall, playground, city, _ = hard_reset_fixture(f, monkeypatch)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, city.id, 55, "create", "solo", "test")
    store.apply(2, city.id, 66, "create", "solo", "other guild")
    old = [ch.add(i) for i, ch in enumerate((f.logs, hall, playground, city, f.chat, f.blocked), 1)]
    chooser = f.welcome.add(7)
    greet = f.welcome.add(8)
    bind_picker(f, chooser)
    welcome_card = city.add(9)  # persisted binding protects even an unpinned current card
    with sqlite3.connect(f.cog.welcome_db) as db:
        db.execute("CREATE TABLE campaign_welcome(guild_id TEXT,channel_id TEXT,message_id TEXT)")
        db.execute("INSERT INTO campaign_welcome VALUES (?,?,?)", ("1", str(city.id), str(welcome_card.id)))
    pin = playground.add(10, pinned=True)
    signup = playground.add(11)
    bind_signup(f, signup)
    previous = f.logs.add(15, author=f.ctx.author.id, content="~cleanupserver preview hard-reset")
    f.ctx.message = previous
    send_index = 100

    async def send(content, **kwargs):
        nonlocal send_index
        send_index += 1
        message = f.logs.add(send_index, age=0, author=f.guild.me.id, content=content)

        async def edit(content, **kwargs):
            message.content = content
            message.edited_at = NOW
            return message

        message.edit = AsyncMock(side_effect=edit)
        return message

    f.ctx.send = AsyncMock(side_effect=send)
    selection = await preview(f, "hard-reset")
    assert selection.hard_reset and not selection.incomplete_scan
    assert {row.id for plan in selection.channels for row in plan.messages} == {msg.id for msg in [*old, previous]}
    assert f.welcome.history_calls == 0
    assert not any(ch.deleted for ch in f.guild.text_channels)
    assert selection.operations
    assert "New Here is untouched" in " ".join(c.args[0] for c in f.ctx.send.call_args_list)
    # Unrelated chat and owner chatter after preview are not deleted.
    newer = f.logs.add(200, age=0)
    apply_cmd = f.logs.add(201, age=0, author=f.ctx.author.id, content=f"~cleanupserver apply {selection.code}")
    f.ctx.message = apply_cmd
    ordinary_new = playground.add(202, age=0)
    await apply(f, selection.code)
    assert all(msg.id not in msg.channel.messages for msg in [*old, previous, apply_cmd])
    assert all(msg.id in msg.channel.messages for msg in (chooser, greet, welcome_card, pin, signup, newer, ordinary_new))
    assert store.load(1, city.id) is None and store.load(2, city.id)
    assert f.welcome.deleted == []
    assert len(f.logs.messages) == 2 and newer.id in f.logs.messages
    result = f.logs.messages[max(i for i in f.logs.messages if i != newer.id)]
    assert "Cleanup complete" in result.content and "Elapsed:" in result.content
    assert "1 newer Bot Logs message(s) remain" in result.content
    assert "Hard reset finished" in result.content


@pytest.mark.asyncio
async def test_hard_reset_one_confirmation_across_normal_caps(fixture, monkeypatch):
    f = fixture
    hall, playground, city, _ = hard_reset_fixture(f, monkeypatch)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, city.id, 55, "create", "solo", "test")
    # Reproduce the live regression (>250 logs), plus older posts and
    # history spanning multiple pages. The ordinary cleanup limits stay intact.
    monkeypatch.setattr(mod, "TOTAL", 300)
    monkeypatch.setattr(mod, "TOTAL_SCAN", 310)
    monkeypatch.setattr(mod, "OLD_TOTAL", 50)
    logs = [f.logs.add(i) for i in range(265)]
    recent = [playground.add(i) for i in range(525)]
    older = [hall.add(i, age=20) for i in range(55)]
    protected = [playground.add(700, pinned=True), f.welcome.add(1)]
    selection = await preview(f, "hard-reset")
    assert selection and not selection.incomplete_scan
    assert sum(len(plan.messages) for plan in selection.channels) == 845
    assert f.welcome.history_calls == 0
    newer = f.logs.add(1000, age=0)
    await apply(f, selection.code)
    assert all(msg.id not in msg.channel.messages for msg in logs + recent + older)
    assert all(msg.id in msg.channel.messages for msg in protected + [newer])
    assert len(f.logs.bulk) == 3 and len(playground.bulk) == 6
    assert len(hall.deleted) == 55 and not hall.bulk
    assert store.load(1, city.id) is None
    assert "845 deleted, 0 skipped, 0 failed" in f.ctx.send.call_args.args[0]
    assert "Hard reset finished" in f.ctx.send.call_args.args[0]
    assert "preview again to select" not in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("blocker", ["permission", "history", "safety_ceiling"])
async def test_hard_reset_incomplete_preview_issues_no_code(fixture, monkeypatch, blocker):
    f = fixture
    hall, playground, city, _ = hard_reset_fixture(f, monkeypatch)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, city.id, 55, "create", "solo", "test")
    for i in range(5):
        playground.add(i)
    if blocker == "permission":
        f.blocked.allowed = False
    elif blocker == "history":
        hall.history_fail = True
    else:
        monkeypatch.setattr(mod, "HARD_RESET_SCAN_MAX", 2)
    assert await preview(f, "hard-reset") is None
    assert "no confirmation code issued" in f.ctx.send.call_args.args[0]
    assert len(playground.messages) == 5 and store.load(1, city.id)


@pytest.mark.asyncio
async def test_hard_reset_permission_loss_after_preview_aborts_before_deletion(fixture, monkeypatch):
    f = fixture
    hall, playground, city, _ = hard_reset_fixture(f, monkeypatch)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, city.id, 55, "create", "solo", "test")
    log = f.logs.add(1)
    selection = await preview(f, "hard-reset")
    playground.allowed = False
    await apply(f, selection.code)
    assert log.id in f.logs.messages and store.load(1, city.id)
    assert "Nothing deleted" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_hard_reset_stale_mapping_or_campaign_aborts_before_any_deletion(fixture, monkeypatch):
    f = fixture
    hall, playground, city, mapping = hard_reset_fixture(f, monkeypatch)
    store = CampaignStore(f.cog.campaign_db)
    store.apply(1, city.id, 55, "create", "solo", "test")
    msg = playground.add(1)
    selection = await preview(f, "hard-reset")
    mapping["1"]["channels"]["campaign-log"] = 16
    await apply(f, selection.code)
    assert msg.id in playground.messages and store.load(1, city.id)
    assert "Nothing deleted" in f.ctx.send.call_args.args[0]
    mapping["1"]["channels"]["campaign-log"] = 15
    selection = await preview(f, "hard-reset")
    store.apply(1, city.id, 55, "explore")
    await apply(f, selection.code)
    assert msg.id in playground.messages and store.load(1, city.id)
    assert "Nothing deleted" in f.ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_hard_reset_no_active_save_still_requires_confirm_and_sets_hall_marker(fixture, monkeypatch):
    from src.campaign_archive import hall_reset_cutoff
    f = fixture
    hard_reset_fixture(f, monkeypatch)
    assert not f.cog.campaign_db.exists()
    selection = await preview(f, "hard-reset")
    assert selection and selection.campaign == () and not selection.channels
    assert not f.cog.campaign_db.exists()
    await apply(f, selection.code)
    assert hall_reset_cutoff(f.cog.campaign_db, f.guild.id) is not None
    assert hall_reset_cutoff(f.cog.campaign_db, 2) is None
