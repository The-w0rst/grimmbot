"""Explicit, bounded, owner-only cleanup of existing Discord text messages."""
from __future__ import annotations

import asyncio
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
import secrets
import sqlite3
import time
from weakref import WeakValueDictionary

import discord
from discord.ext import commands

from src.activity_logger import audit_action
from src import cleanup_receipts
from src.command_routing import private_logs
from src.campaign import DB_PATH as CAMPAIGN_DB
from src.reaction_role_store import DB_PATH as SIGNUP_DB
from src.server_layout import configured_text_channel, read_state

PICKER_DB = Path(__file__).resolve().parents[1] / "config" / "onboarding_picker.sqlite3"

TTL = 300
PER_CHANNEL = 250
OLD_PER_CHANNEL = 50
TOTAL = 1500
OLD_TOTAL = 200
SCAN = 501
TOTAL_SCAN = 5000
# Hard reset must either preview a complete snapshot or issue no code.
HARD_RESET_SCAN_MAX = 100_000
BATCH = 100
BULK_AGE = timedelta(days=14, minutes=-5)
SAFE_TYPES = {discord.MessageType.default, discord.MessageType.reply}


@dataclass(frozen=True)
class Selected:
    id: int
    edited_at: object
    old: bool


@dataclass(frozen=True)
class ChannelPlan:
    id: int
    messages: tuple[Selected, ...]


@dataclass(frozen=True)
class Preview:
    guild_id: int
    owner_id: int
    channel_id: int
    code: str
    expires: float
    cutoff: int
    channels: tuple[ChannelPlan, ...]
    campaign: tuple | None = None
    incomplete_scan: bool = False
    campaign_channel_id: int | None = None
    hard_reset: bool = False
    special_channels: tuple[int, ...] = ()
    operations: tuple[OperationPost, ...] = ()
    target_channels: tuple[int, ...] = ()


@dataclass(frozen=True)
class OperationPost:
    id: int
    author: int
    content: str
    edited_at: object
    progress: bool = False


def snapshot_campaigns(path, guild_id, *, hard_reset=False):
    from src.campaign_archive import snapshot_campaigns as snapshot
    return snapshot(path, guild_id, hard_reset=hard_reset)


def archive_campaigns(path, guild_id, snapshot, *, hard_reset=False):
    from src.campaign_archive import archive_campaigns as archive
    return archive(path, guild_id, snapshot, hard_reset=hard_reset)


def snapshot_completed_campaign(path, guild_id, channel_id):
    from src.campaign_archive import snapshot_completed_campaign as snapshot
    return snapshot(path, guild_id, channel_id)


def archive_completed_campaign(path, guild_id, channel_id, snapshot):
    from src.campaign_archive import archive_completed_campaign as archive
    return archive(path, guild_id, channel_id, snapshot)


def campaign_channel(guild):
    """Resolve the one configured campaign channel; refuse stale/ambiguous mappings."""
    mapping = read_state().get(str(guild.id), {}).get("channels", {})
    channel_id = mapping.get("campaign")
    if channel_id is not None:
        channel = guild.get_channel(channel_id)
        if channel in guild.text_channels:
            return channel
        raise ValueError("The configured campaign channel is unavailable.")
    channels = [c for c in guild.text_channels if c.name.casefold() == "neon-goon-city"]
    if len(channels) != 1:
        raise ValueError("Configure exactly one Neon Goon City campaign channel before cleanup.")
    return channels[0]


def signup_ids(path, guild_id):
    """Read-only lookup of persisted reaction role messages; fail closed on DB errors."""
    path = Path(path)
    if not path.exists():
        return set()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT channel_id, message_id FROM reaction_roles WHERE guild_id=?", (guild_id,))
        return {(int(channel), int(message)) for channel, message in rows}


def picker_binding(path, guild_id):
    """The persisted onboarding chooser is protected, without creating or editing its database."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT channel_id, message_id FROM onboarding_picker WHERE guild_id=?",
                             (guild_id,)).fetchone()
            return tuple(map(int, row)) if row else None
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return None


def campaign_welcome_ids(path, guild_id):
    path = Path(path)
    if not path.exists():
        return set()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT channel_id,message_id FROM campaign_welcome WHERE guild_id=? AND message_id IS NOT NULL",
                          (str(guild_id),))
        return {(int(channel), int(message)) for channel, message in rows}


def hard_reset_channels(guild, state):
    """Only the verified private Bot Logs and exact configured Hall may be unreserved."""
    logs = private_logs(guild)
    if logs is None:
        raise ValueError("Hard reset requires a verified private Bot Logs channel.")
    mapping = state.get("channels", {})
    hall_id = mapping.get("campaign-log")
    if hall_id is not None:
        hall = guild.get_channel(hall_id)
        if hall not in guild.text_channels:
            raise ValueError("The configured Hall of Heroes is unavailable.")
    else:
        halls = [channel for channel in guild.text_channels if channel.name.casefold() in
                 {"neon-hall-of-heroes", "neon-goon-city-log"}]
        if len(halls) > 1:
            raise ValueError("Multiple Hall of Heroes channels; resolve the ambiguity first.")
        hall = halls[0] if halls else None
    if hall is not None and hall.id == logs.id:
        raise ValueError("Hall and Bot Logs must be distinct.")
    return tuple(sorted([logs.id] + ([hall.id] if hall is not None else [])))


def protected_ids(guild, picker, *, hard_reset=False):
    # Read the mapping directly, so a malformed config never silently falls through.
    state = read_state().get(str(guild.id), {})
    mapping = state.get("channels", {})
    reserved = {mapping.get("bot-logs"), mapping.get("campaign-log")}
    welcome = {mapping.get("welcome"), state.get("arrival_gate", {}).get("welcome_id")}
    for key, fallback in (("bot-logs", "bot-logs"), ("welcome", "new-here")):
        channel = configured_text_channel(guild, key, fallback)
        if channel is not None:
            (reserved if key == "bot-logs" else welcome).add(channel.id)
    reserved.update(c.id for c in guild.text_channels if c.name.casefold() in {
        "bot-logs", "neon-hall-of-heroes", "neon-goon-city-log",
    })
    if hard_reset:
        reserved.difference_update(hard_reset_channels(guild, state))
    welcome.add(getattr(getattr(guild, "system_channel", None), "id", None))
    welcome.update(c.id for c in guild.text_channels if c.name.casefold() in {"new-here", "welcome"})
    # Without a known exact chooser binding, do not clear any welcome history.
    if hard_reset:
        # New Here and any system/welcome/chooser channel are entirely untouched.
        if picker is not None:
            welcome.add(picker[0])
        reserved.update(welcome)
    else:
        reserved.update(channel_id for channel_id in welcome if picker is None or channel_id != picker[0])
    return reserved


def channel_allowed(guild, channel, reserved):
    if (channel.id in reserved or channel.type != discord.ChannelType.text or channel.guild.id != guild.id):
        return False
    if guild.me is None:
        return False
    perms = channel.permissions_for(guild.me)
    return all(getattr(perms, flag, False) for flag in ("view_channel", "read_message_history", "manage_messages"))


def message_allowed(message, channel_id, cutoff, signup):
    flags = getattr(message, "flags", None)
    return (message.id < cutoff and message.channel.id == channel_id and not message.pinned
            and message.type in SAFE_TYPES and not getattr(flags, "has_thread", False)
            and not getattr(flags, "crossposted", False) and not getattr(flags, "is_crossposted", False)
            and (channel_id, message.id) not in signup)


class ServerCleanupCog(commands.Cog):
    """Preview and remove an exact bounded batch of unprotected text messages."""

    def __init__(self, bot, signup_db=None, picker_db=None, campaign_db=None,
                 clock=time.monotonic, utcnow=discord.utils.utcnow, welcome_db=None):
        self.bot = bot
        self.signup_db = SIGNUP_DB if signup_db is None else signup_db
        self.picker_db = PICKER_DB if picker_db is None else picker_db
        self.campaign_db = CAMPAIGN_DB if campaign_db is None else campaign_db
        self.welcome_db = (Path(self.campaign_db).with_name("campaign_welcome.sqlite3")
                           if welcome_db is None else welcome_db)
        self.clock = clock
        self.utcnow = utcnow
        self.pending = {}
        self.locks = WeakValueDictionary()

    def _owner(self, ctx):
        guild = getattr(ctx, "guild", None)
        author = getattr(ctx, "author", None)
        if guild is None or author is None or author.bot or guild.owner_id != author.id:
            return False
        logs = private_logs(guild)
        return logs is not None and logs.id == ctx.channel.id

    async def _send(self, ctx, text):
        # Permissions may have changed during a long cleanup. Never announce
        # the administrative result in a channel that is no longer private.
        if not self._owner(ctx):
            return
        lines = text.splitlines()
        chunk = ""
        sent = []
        for line in lines:
            if len(chunk) + len(line) + 1 > 1900:
                if not self._owner(ctx):
                    return tuple(sent)
                sent.append(await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none()))
                chunk = ""
            chunk += ("\n" if chunk else "") + line
        if chunk and self._owner(ctx):
            sent.append(await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none()))
        return tuple(sent)

    @staticmethod
    def _progress_text(selected, deleted, skipped, failed, *, stopped=False):
        processed = deleted + skipped + failed
        remaining = selected - processed
        filled = 20 * processed // selected if selected else 20
        percent = 100 * processed // selected if selected else 100
        bar = "\u2588" * filled + "\u2591" * (20 - filled)
        status = ("Stopped" if stopped else "Message processing finished" if not remaining
                  else "Checking and cleaning confirmed messages")
        return (f"**Cleanup progress — {status}**\n"
                f"`{bar}` {percent}% ({processed}/{selected})\n"
                f"Deleted: {deleted} | Skipped: {skipped} | Failed: {failed} | Remaining: {remaining}")

    async def _start_progress(self, ctx, selected):
        try:
            return await ctx.send(self._progress_text(selected, 0, 0, 0),
                                  allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            # The progress display is optional; never change deletion eligibility.
            return None

    async def _update_progress(self, ctx, progress, selected, deleted, skipped, failed, *, stopped=False):
        if progress is not None and self._owner(ctx):
            try:
                await progress.edit(content=self._progress_text(selected, deleted, skipped, failed, stopped=stopped),
                                    allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                # Keep the final result independent of a failed display edit.
                pass

    async def _recent_page(self, channel, batch):
        """Freshly read up to 100 recent messages, anchored to the exact approved IDs."""
        ids = {row.id for row in batch if not row.old}
        if not ids:
            return {}
        return {message.id: message async for message in
                channel.history(limit=100, before=discord.Object(id=max(ids) + 1))
                if message.id in ids}

    async def _protections(self, guild, *, hard_reset=False, expected_special=None):
        picker = await asyncio.to_thread(picker_binding, self.picker_db, guild.id)
        if hard_reset and expected_special is not None:
            if hard_reset_channels(guild, read_state().get(str(guild.id), {})) != expected_special:
                raise ValueError("Hard-reset channels changed.")
        reserved = protected_ids(guild, picker, hard_reset=hard_reset)
        signup = await asyncio.to_thread(signup_ids, self.signup_db, guild.id)
        if picker:
            signup.add(picker)
        signup.update(await asyncio.to_thread(campaign_welcome_ids, self.welcome_db, guild.id))
        return reserved, signup

    @staticmethod
    def _hard_target_ids(guild, reserved):
        return tuple(sorted(channel.id for channel in guild.text_channels
                            if channel.type == discord.ChannelType.text and channel.id not in reserved))

    async def _preview_protections(self, guild, preview):
        reserved, signup = await self._protections(
            guild, hard_reset=preview.hard_reset,
            expected_special=preview.special_channels if preview.hard_reset else None)
        if preview.hard_reset and (set(preview.special_channels) & reserved or
                                   self._hard_target_ids(guild, reserved) != preview.target_channels):
            raise ValueError("Hard-reset protection or channel scope changed.")
        return reserved, signup

    @staticmethod
    def _operation(message, author_id, channel_id, *, progress=False):
        if (message is not None and isinstance(getattr(message, "id", None), int)
                and getattr(getattr(message, "author", None), "id", None) == author_id
                and getattr(getattr(message, "channel", None), "id", None) == channel_id
                and isinstance(getattr(message, "content", None), str)):
            return OperationPost(message.id, author_id, message.content, message.edited_at, progress)
        return None

    async def _remove_operations(self, ctx, preview, posts):
        """Delete only the known invocation and own operation posts, not newer unrelated chat."""
        deleted = remaining = 0
        guild, channel = ctx.guild, ctx.channel
        for post in {p.id: p for p in posts if p is not None}.values():
            try:
                reserved, signup = await self._preview_protections(guild, preview)
                if (not self._owner(ctx) or not channel_allowed(guild, channel, reserved)):
                    remaining += 1
                    continue
                message = await channel.fetch_message(post.id)
                if (message.id != post.id or getattr(message.author, "id", None) != post.author
                        or not message_allowed(message, channel.id, 1 << 64, signup)
                        or (not post.progress and message.edited_at != post.edited_at)
                        or (not post.progress and message.content != post.content)
                        or (post.progress and not message.content.startswith("**Cleanup progress — "))):
                    remaining += 1
                    continue
                cleanup_receipts.mark(self.bot, guild.id, channel.id, [post.id])
                await message.delete()
                deleted += 1
            except discord.NotFound:
                pass
            except (discord.HTTPException, OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
                cleanup_receipts.clear(self.bot, guild.id, channel.id, [post.id])
                remaining += 1
        return deleted, remaining

    async def _new_logs_count(self, ctx, preview):
        if not self._owner(ctx):
            return "Newer Bot Logs history could not be verified."
        try:
            count = sum([1 async for _ in ctx.channel.history(
                limit=BATCH, after=discord.Object(id=preview.cutoff - 1))])
        except (discord.HTTPException, TypeError, AttributeError):
            return "Newer Bot Logs history could not be verified."
        return (f"{'At least ' if count == BATCH else ''}{count} newer Bot Logs message(s) remain; "
                "unrelated posts were not selected.")

    @commands.group(name="cleanupserver", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def cleanup_server(self, ctx):
        """Owner only: irreversible text-message cleanup, exact preview required."""
        if self._owner(ctx):
            await self._send(ctx, "Use ~cleanupserver preview to list exactly how many messages would be deleted, "
                                  "then ~cleanupserver apply <code> within five minutes. No action before confirmation. "
                                  "Optional: ~cleanupserver preview campaign also previews a campaign save reset; "
                                  "~cleanupserver preview campaign-only resets one completed Neon Goon City campaign and its chat only. "
                                  "~cleanupserver preview hard-reset also clears Hall of Heroes and Bot Logs, resets campaign saves, "
                                  "and leaves New Here and server setup untouched.")

    @cleanup_server.command(name="preview")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def preview(self, ctx, mode: str = "text"):
        """Dry-run a bounded cleanup or a complete hard-reset snapshot."""
        if not self._owner(ctx):
            return
        mode = mode.casefold()
        hard_reset = mode == "hard-reset"
        if mode not in {"text", "campaign", "campaign-only", "hard-reset"}:
            await self._send(ctx, "Choose ~cleanupserver preview, ~cleanupserver preview campaign, or "
                                  "~cleanupserver preview campaign-only, or ~cleanupserver preview hard-reset.")
            return
        guild = ctx.guild
        lock = self.locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            self.pending.pop(guild.id, None)
            self.pending = {key: value for key, value in self.pending.items() if value.expires > self.clock()}
            try:
                special = hard_reset_channels(guild, read_state().get(str(guild.id), {})) if hard_reset else ()
                reserved, signup = await self._protections(guild, hard_reset=hard_reset, expected_special=special)
                if hard_reset and set(special) & reserved:
                    raise ValueError("Hard-reset Hall or Bot Logs overlaps a protected welcome channel.")
                target = campaign_channel(guild) if mode == "campaign-only" else None
                if target is not None:
                    if not channel_allowed(guild, target, reserved):
                        raise ValueError("Neon Goon City is protected or Goon lacks message cleanup permissions.")
                    campaign = await asyncio.to_thread(snapshot_completed_campaign, self.campaign_db, guild.id, target.id)
                else:
                    campaign = (await asyncio.to_thread(snapshot_campaigns, self.campaign_db, guild.id,
                                                        hard_reset=hard_reset)
                                if mode in {"campaign", "hard-reset"} else None)
            except ValueError as exc:
                # Only our own expected errors should be shown; malformed data stays private.
                public = str(exc)
                safe = ("No saved campaign", "The campaign must", "Campaign collectibles", "The configured campaign",
                        "Configure exactly one", "Neon Goon City is protected", "Hard reset requires",
                        "The configured Hall", "Multiple Hall", "Hall and Bot Logs", "Hard-reset Hall")
                await self._send(ctx, public if public.startswith(safe) else
                                 "Cleanup preview stopped: protected channel, reaction-role or campaign data is unavailable.")
                return
            except (OSError, TypeError, AttributeError, sqlite3.Error):
                await self._send(ctx, "Cleanup preview stopped: protected channel, reaction-role or campaign data is unavailable.")
                return
            cutoff = discord.utils.time_snowflake(self.utcnow(), high=False)
            age_boundary = discord.utils.time_snowflake(self.utcnow() - BULK_AGE, high=True)
            plans, lines = [], ["**Irreversible text cleanup preview** — nothing has been deleted."]
            total = old_total = inspected = 0
            incomplete_scan = False
            if hard_reset:
                lines.append("**Hard reset:** clears eligible old chat including Gooning, Non-Gooning, Bot Playground, "
                             "Hall of Heroes and private Bot Logs, and resets the active campaign. New Here is untouched. "
                             "This exact operation's own preview/apply commands, preview outputs and progress post "
                             "may also be removed after processing; the final report stays. Unrelated newer chat is never selected.")
            if target is not None:
                lines.append(f"**Campaign-only: <#{target.id}>.** No other channel history or campaign saves will be touched.")
            for channel in ([target] if target is not None else guild.text_channels):
                label = f"<#{channel.id}>"
                if not channel_allowed(guild, channel, reserved):
                    if hard_reset and channel.id not in reserved and channel.type == discord.ChannelType.text:
                        incomplete_scan = True
                        lines.append(f"{label}: blocked by missing cleanup permissions; hard reset will not finish.")
                    else:
                        lines.append(f"{label}: excluded (protected, nonstandard text channel, or missing permissions).")
                    continue
                if not hard_reset and (total >= TOTAL or inspected >= TOTAL_SCAN):
                    incomplete_scan = True
                    lines.append(f"{label}: not scanned (server cap reached; preview again later).")
                    continue
                selected, old_count, seen, truncated = [], 0, 0, False
                try:
                    async for message in channel.history(limit=None if hard_reset else SCAN, before=discord.Object(id=cutoff)):
                        seen += 1
                        if (hard_reset and inspected >= HARD_RESET_SCAN_MAX) or (
                                not hard_reset and (seen >= SCAN or inspected >= TOTAL_SCAN)):
                            truncated = True
                            break
                        inspected += 1
                        if not message_allowed(message, channel.id, cutoff, signup):
                            continue
                        if not hard_reset and (len(selected) >= PER_CHANNEL or total + len(selected) >= TOTAL):
                            truncated = True
                            break
                        old = message.id <= age_boundary
                        if not hard_reset and old and (old_count >= OLD_PER_CHANNEL or old_total + old_count >= OLD_TOTAL):
                            truncated = True
                            continue
                        selected.append(Selected(message.id, message.edited_at, old))
                        old_count += int(old)
                except discord.HTTPException:
                    incomplete_scan = True
                    lines.append(f"{label}: skipped (Discord declined history read).")
                    continue
                if selected:
                    plans.append(ChannelPlan(channel.id, tuple(selected)))
                total += len(selected)
                old_total += old_count
                incomplete_scan |= truncated
                status = "; more history may remain" if truncated else ""
                lines.append(f"{label}: {len(selected)} selected ({old_count} older, individually deleted){status}.")
            protected = ("New Here, " if hard_reset else "Bot Logs, Neon Hall of Heroes, ")
            lines.append(f"Total: {total} messages, including {old_total} older messages. Pinned posts, reaction-role "
                         f"signups, onboarding chooser, campaign welcome, {protected}thread starters, and system posts are excluded. "
                         + ("" if hard_reset else "Welcome history is excluded if no saved chooser can be verified. ")
                         + "Roles, channels, members, permissions, artwork, shared collectibles, normal server XP/tags, "
                         "relationships, gift inventories and local moderation/audit records are not reset.")
            if campaign is None:
                lines.append("Campaign saves and character sheets are not reset (text-only preview).")
            else:
                lines.append(f"**Campaign reset requested: {len(campaign)} saved campaign(s).** "
                             "Character sheets, campaign XP, credits, gear, and pending equipment trades reset. "
                             "Old campaign saves are archived privately. Shared collectibles are NOT reset.")
                if hard_reset:
                    lines.append("The previous Hall's queued public text and archived rankings will not be reposted after this reset.")
                if incomplete_scan and not hard_reset:
                    lines.append("This is a partial batch only. Campaign reset will wait until a later complete cleanup.")
            if hard_reset:
                lines.append("One complete preview covers all eligible messages before the cutoff; "
                             f"recent deletions use batches of up to {BATCH}, older posts individually. "
                             f"Safety ceiling: {HARD_RESET_SCAN_MAX:,} inspected entries; no partial reset. "
                             "New posts never selected.")
                if incomplete_scan:
                    lines.append("Hard reset blocked: could not scan the complete history within safety limits or permissions. "
                                 "Nothing deleted and no confirmation code issued. Resolve the blocker and preview again.")
                    await self._send(ctx, "\n".join(lines))
                    return
            else:
                lines.append(f"Limits: {PER_CHANNEL}/channel, {TOTAL}/server; older posts: {OLD_PER_CHANNEL}/channel, "
                             f"{OLD_TOTAL}/server; history inspected: {SCAN - 1}/channel, {TOTAL_SCAN}/server. New posts never selected.")
            if total or campaign or hard_reset:
                code = secrets.token_hex(8)
                selection = Preview(guild.id, ctx.author.id, ctx.channel.id, code,
                                    self.clock() + TTL, cutoff, tuple(plans), campaign, incomplete_scan,
                                    target.id if target is not None else None, hard_reset, special,
                                    target_channels=self._hard_target_ids(guild, reserved) if hard_reset else ())
                lines.append(f"To permanently delete only this selection within five minutes: `~cleanupserver apply {code}`")
                sent = await self._send(ctx, "\n".join(lines))
                if hard_reset:
                    operations = [self._operation(getattr(ctx, "message", None), ctx.author.id, ctx.channel.id)]
                    operations.extend(self._operation(message, guild.me.id, ctx.channel.id) for message in (sent or ()))
                    selection = replace(selection, operations=tuple(p for p in operations if p is not None))
                if self._owner(ctx):
                    self.pending[guild.id] = selection
            else:
                lines.append("Nothing eligible selected. No confirmation code issued.")
                await self._send(ctx, "\n".join(lines))

    @cleanup_server.command(name="apply")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def apply(self, ctx, code: str):
        """Delete only exact confirmed IDs; recheck protections and permissions first."""
        if not self._owner(ctx):
            return
        guild = ctx.guild
        lock = self.locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            preview = self.pending.get(guild.id)
            if (preview is None or preview.guild_id != guild.id or preview.owner_id != ctx.author.id
                    or preview.channel_id != ctx.channel.id or preview.expires <= self.clock()
                    or not secrets.compare_digest(preview.code, code)):
                await self._send(ctx, "No matching cleanup preview. Request a new preview.")
                return
            # Consume immediately, even on partial errors. Never retry a destructive preview.
            del self.pending[guild.id]
            started = self.clock()
            if preview.campaign is not None:
                try:
                    if preview.hard_reset:
                        reserved, _ = await self._preview_protections(guild, preview)
                        if any((channel := guild.get_channel(target)) is None or
                               not channel_allowed(guild, channel, reserved)
                               for target in preview.target_channels):
                            raise ValueError("Hard-reset channel lost permissions.")
                    if preview.campaign_channel_id is not None:
                        target = campaign_channel(guild)
                        reserved, _ = await self._preview_protections(guild, preview)
                        if target.id != preview.campaign_channel_id or not channel_allowed(guild, target, reserved):
                            raise ValueError("Campaign channel changed.")
                        current = await asyncio.to_thread(snapshot_completed_campaign, self.campaign_db, guild.id, target.id)
                    else:
                        current = await asyncio.to_thread(snapshot_campaigns, self.campaign_db, guild.id,
                                                          hard_reset=preview.hard_reset)
                    if current != preview.campaign:
                        raise ValueError("Campaign changed.")
                except (ValueError, OSError, TypeError, AttributeError, sqlite3.Error):
                    await self._send(ctx, "Campaign saves changed or are unavailable. Nothing deleted; confirmation consumed. "
                                          "Preview again before resetting.")
                    return
            selected = sum(len(channel.messages) for channel in preview.channels)
            deleted = skipped = failed = 0
            stopped = False
            progress = await self._start_progress(ctx, selected)
            for plan in preview.channels:
                for offset in range(0, len(plan.messages), BATCH):
                    batch = plan.messages[offset:offset + BATCH]
                    try:
                        reserved, signup = await self._preview_protections(guild, preview)
                        if preview.campaign_channel_id is not None and campaign_channel(guild).id != preview.campaign_channel_id:
                            raise ValueError("Campaign channel changed.")
                    except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
                        stopped = True
                        break
                    channel = guild.get_channel(plan.id)
                    if not self._owner(ctx) or channel is None or not channel_allowed(guild, channel, reserved):
                        skipped += len(batch)
                        await self._update_progress(ctx, progress, selected, deleted, skipped, failed)
                        continue
                    recent, older = [], []
                    try:
                        page = await self._recent_page(channel, batch)
                    except discord.HTTPException:
                        # Do not delete recent messages on an unverified page failure.
                        page = None
                    for row in batch:
                        if page is None and not row.old:
                            failed += 1
                            continue
                        try:
                            # Sparse pages may not include every approved ID. Individually
                            # verify missing IDs and all older messages without expanding scope.
                            message = page.get(row.id) if page is not None else None
                            if message is None:
                                message = await channel.fetch_message(row.id)
                        except discord.NotFound:
                            skipped += 1
                            continue
                        except discord.HTTPException:
                            failed += 1
                            continue
                        if (message.id != row.id or message.edited_at != row.edited_at
                                or not message_allowed(message, plan.id, preview.cutoff, signup)):
                            skipped += 1
                            continue
                        # A formerly-recent message ageing past the threshold was not
                        # explicitly approved for individual deletion; skip it.
                        now_boundary = discord.utils.time_snowflake(self.utcnow() - BULK_AGE, high=True)
                        if not row.old and message.id <= now_boundary:
                            skipped += 1
                            continue
                        (older if row.old else recent).append((row, message))
                    # Recheck signup and reserved channel IDs immediately before deletion.
                    try:
                        reserved, signup = await self._preview_protections(guild, preview)
                        if preview.campaign_channel_id is not None and campaign_channel(guild).id != preview.campaign_channel_id:
                            raise ValueError("Campaign channel changed.")
                    except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
                        stopped = True
                        break
                    if not self._owner(ctx) or not channel_allowed(guild, channel, reserved):
                        skipped += len(recent) + len(older)
                        await self._update_progress(ctx, progress, selected, deleted, skipped, failed)
                        continue
                    now_boundary = discord.utils.time_snowflake(self.utcnow() - BULK_AGE, high=True)
                    accepted = [(row, msg) for row, msg in recent
                                if msg.id == row.id and msg.edited_at == row.edited_at and msg.id > now_boundary
                                and message_allowed(msg, plan.id, preview.cutoff, signup)]
                    skipped += len(recent) - len(accepted)
                    recent = accepted
                    if recent:
                        ids = [row.id for row, _ in recent]
                        cleanup_receipts.mark(self.bot, guild.id, channel.id, ids)
                        try:
                            # Discord's bulk endpoint accepts 2–100 recent messages; a
                            # single eligible recent message uses its ordinary delete.
                            await channel.delete_messages([msg for _, msg in recent])
                            deleted += len(recent)
                        except discord.HTTPException:
                            cleanup_receipts.clear(self.bot, guild.id, channel.id, ids)
                            # Never blindly retry a failed bulk request or older fallback.
                            failed += len(recent)
                    await self._update_progress(ctx, progress, selected, deleted, skipped, failed)
                    for index, (row, message) in enumerate(older):
                        try:
                            reserved, signup = await self._preview_protections(guild, preview)
                            if preview.campaign_channel_id is not None and campaign_channel(guild).id != preview.campaign_channel_id:
                                raise ValueError("Campaign channel changed.")
                            if not self._owner(ctx) or not channel_allowed(guild, channel, reserved):
                                skipped += 1
                                continue
                            # Old posts are independently re-fetched before individual deletion.
                            message = await channel.fetch_message(row.id)
                            if (message.id != row.id or message.edited_at != row.edited_at
                                    or not message_allowed(message, plan.id, preview.cutoff, signup)):
                                skipped += 1
                                continue
                            cleanup_receipts.mark(self.bot, guild.id, channel.id, [row.id])
                            await message.delete()
                            deleted += 1
                        except discord.NotFound:
                            cleanup_receipts.clear(self.bot, guild.id, channel.id, [row.id])
                            skipped += 1
                        except discord.HTTPException:
                            cleanup_receipts.clear(self.bot, guild.id, channel.id, [row.id])
                            failed += 1
                        except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
                            stopped = True
                            break
                        finally:
                            if (index + 1) % 10 == 0:
                                await self._update_progress(ctx, progress, selected, deleted, skipped, failed)
                    if stopped:
                        break
                if stopped:
                    break
            await self._update_progress(ctx, progress, selected, deleted, skipped, failed, stopped=stopped)
            skipped = selected - deleted - failed
            campaign_note = ""
            campaign_count = None
            if preview.campaign is not None:
                if failed or skipped or stopped or preview.incomplete_scan or not self._owner(ctx):
                    campaign_note = "Campaign saves left untouched because text cleanup was incomplete. "
                else:
                    try:
                        if preview.hard_reset:
                            reserved, _ = await self._preview_protections(guild, preview)
                            if any((channel := guild.get_channel(target)) is None or
                                   not channel_allowed(guild, channel, reserved)
                                   for target in preview.target_channels):
                                raise ValueError("Hard-reset channel lost permissions.")
                        if preview.campaign_channel_id is not None:
                            target = campaign_channel(guild)
                            reserved, _ = await self._preview_protections(guild, preview)
                            if target.id != preview.campaign_channel_id or not channel_allowed(guild, target, reserved):
                                raise ValueError("Campaign channel changed.")
                            await asyncio.to_thread(
                                archive_completed_campaign, self.campaign_db, guild.id, target.id, preview.campaign
                            )
                            campaign_count = 1
                        else:
                            campaign_count = await asyncio.to_thread(
                                archive_campaigns, self.campaign_db, guild.id, preview.campaign,
                                hard_reset=preview.hard_reset,
                            )
                        campaign_note = f"{campaign_count} campaign save(s) archived and reset. "
                    except (ValueError, OSError, TypeError, AttributeError, sqlite3.Error):
                        campaign_note = "Campaign saves changed or archive failed; campaign saves left untouched. "
            operation_note = ""
            if preview.hard_reset:
                if campaign_count is not None:
                    # The atomic campaign marker already suppresses old records
                    # even if local Hall compaction is deferred to Curse's next command.
                    try:
                        from src.campaign_archive import hall_reset_cutoff
                        from src.campaign_hall import HallStore
                        cutoff = await asyncio.to_thread(hall_reset_cutoff, self.campaign_db, guild.id)
                        hall_path = Path(self.campaign_db).with_name("campaign_hall.sqlite3")
                        if cutoff is not None and hall_path.exists():
                            await asyncio.to_thread(HallStore(hall_path).discard_reset_history, guild.id, cutoff)
                    except (OSError, ValueError, TypeError, sqlite3.Error):
                        operation_note += "Local Hall delivery cleanup deferred; old records remain suppressed. "
                posts = list(preview.operations)
                posts.append(self._operation(getattr(ctx, "message", None), ctx.author.id, ctx.channel.id))
                posts.append(self._operation(progress, guild.me.id, ctx.channel.id, progress=True))
                removed, retained = await self._remove_operations(ctx, preview, posts)
                operation_note += f"Removed {removed} operation post(s); {retained} could not safely be removed. "
                operation_note += await self._new_logs_count(ctx, preview) + " "
                operation_note += "Protected posts and unrelated messages after preview in all channels remain. "
                operation_note += ("Hard reset finished for this approved selection. "
                                   if campaign_count is not None else
                                   "Hard reset not complete: fix the reported blocker and preview again. ")
            success = audit_action("server_cleanup_deleted", guild.id, actor_id=ctx.author.id, count=deleted)
            success = audit_action("server_cleanup_skipped", guild.id, actor_id=ctx.author.id, count=skipped) and success
            success = audit_action("server_cleanup_failed", guild.id, actor_id=ctx.author.id, count=failed) and success
            if campaign_count is not None:
                success = audit_action("server_cleanup_campaign_reset", guild.id, actor_id=ctx.author.id,
                                       count=campaign_count) and success
            elapsed = max(0.0, self.clock() - started)
            speed = f"{deleted / elapsed:.1f} deletions/s" if elapsed > 0 else "speed not measurable"
            await self._send(ctx, f"Cleanup complete: {deleted} deleted, {skipped} skipped, {failed} failed (selected {selected}). "
                                  + f"Elapsed: {elapsed:.1f}s ({speed}). "
                                  + campaign_note + operation_note
                                  + ("Stopped because protected data became unavailable. " if stopped else "")
                                  + ("Local audit could not be written. " if not success else "")
                                  + ("Confirmation consumed." if preview.hard_reset and campaign_count is not None else
                                     "Confirmation consumed; preview again to select any remaining messages."))


async def setup(bot):
    await bot.add_cog(ServerCleanupCog(bot))
