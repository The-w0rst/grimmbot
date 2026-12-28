"""Explicit, bounded, owner-only cleanup of existing Discord text messages."""
import asyncio
from contextlib import closing
from dataclasses import dataclass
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


def snapshot_campaigns(path, guild_id):
    from src.campaign_archive import snapshot_campaigns as snapshot
    return snapshot(path, guild_id)


def archive_campaigns(path, guild_id, snapshot):
    from src.campaign_archive import archive_campaigns as archive
    return archive(path, guild_id, snapshot)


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


def protected_ids(guild, picker):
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
        "neon-hall-of-heroes", "neon-goon-city-log",
    })
    welcome.add(getattr(getattr(guild, "system_channel", None), "id", None))
    welcome.update(c.id for c in guild.text_channels if c.name.casefold() in {"new-here", "welcome"})
    # Without a known exact chooser binding, do not clear any welcome history.
    reserved.update(channel_id for channel_id in welcome if picker is None or channel_id != picker[0])
    return reserved


def channel_allowed(guild, channel, reserved):
    if (channel.id in reserved or channel.name.casefold() in {"bot-logs", "neon-hall-of-heroes", "neon-goon-city-log"}
            or channel.type != discord.ChannelType.text or channel.guild.id != guild.id):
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
                 clock=time.monotonic, utcnow=discord.utils.utcnow):
        self.bot = bot
        self.signup_db = SIGNUP_DB if signup_db is None else signup_db
        self.picker_db = PICKER_DB if picker_db is None else picker_db
        self.campaign_db = CAMPAIGN_DB if campaign_db is None else campaign_db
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
        for line in lines:
            if len(chunk) + len(line) + 1 > 1900:
                await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())
                chunk = ""
            chunk += ("\n" if chunk else "") + line
        if chunk:
            await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())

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

    async def _protections(self, guild):
        picker = await asyncio.to_thread(picker_binding, self.picker_db, guild.id)
        reserved = protected_ids(guild, picker)
        signup = await asyncio.to_thread(signup_ids, self.signup_db, guild.id)
        if picker:
            signup.add(picker)
        return reserved, signup

    @commands.group(name="cleanupserver", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def cleanup_server(self, ctx):
        """Owner only: irreversible text-message cleanup, exact preview required."""
        if self._owner(ctx):
            await self._send(ctx, "Use ~cleanupserver preview to list exactly how many messages would be deleted, "
                                  "then ~cleanupserver apply <code> within five minutes. No action before confirmation. "
                                  "Optional: ~cleanupserver preview campaign also previews a campaign save reset; "
                                  "~cleanupserver preview campaign-only resets one completed Neon Goon City campaign and its chat only.")

    @cleanup_server.command(name="preview")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def preview(self, ctx, mode: str = "text"):
        """Show exact bounded cleanup selection in private Bot Logs, with no deletions."""
        if not self._owner(ctx):
            return
        if mode.casefold() not in {"text", "campaign", "campaign-only"}:
            await self._send(ctx, "Choose ~cleanupserver preview, ~cleanupserver preview campaign, or "
                                  "~cleanupserver preview campaign-only.")
            return
        guild = ctx.guild
        lock = self.locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            self.pending.pop(guild.id, None)
            self.pending = {key: value for key, value in self.pending.items() if value.expires > self.clock()}
            try:
                reserved, signup = await self._protections(guild)
                target = campaign_channel(guild) if mode.casefold() == "campaign-only" else None
                if target is not None:
                    if not channel_allowed(guild, target, reserved):
                        raise ValueError("Neon Goon City is protected or Goon lacks message cleanup permissions.")
                    campaign = await asyncio.to_thread(snapshot_completed_campaign, self.campaign_db, guild.id, target.id)
                else:
                    campaign = (await asyncio.to_thread(snapshot_campaigns, self.campaign_db, guild.id)
                                if mode.casefold() == "campaign" else None)
            except ValueError as exc:
                # Only our own expected errors should be shown; malformed data stays private.
                public = str(exc)
                safe = ("No saved campaign", "The campaign must", "Campaign collectibles", "The configured campaign",
                        "Configure exactly one", "Neon Goon City is protected")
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
            if target is not None:
                lines.append(f"**Campaign-only: <#{target.id}>.** No other channel history or campaign saves will be touched.")
            for channel in ([target] if target is not None else guild.text_channels):
                label = f"<#{channel.id}>"
                if not channel_allowed(guild, channel, reserved):
                    lines.append(f"{label}: excluded (protected, nonstandard text channel, or missing permissions).")
                    continue
                if total >= TOTAL or inspected >= TOTAL_SCAN:
                    incomplete_scan = True
                    lines.append(f"{label}: not scanned (server cap reached; preview again later).")
                    continue
                selected, old_count, seen, truncated = [], 0, 0, False
                try:
                    async for message in channel.history(limit=SCAN, before=discord.Object(id=cutoff)):
                        seen += 1
                        if seen >= SCAN or inspected >= TOTAL_SCAN:
                            truncated = True
                            break
                        inspected += 1
                        if not message_allowed(message, channel.id, cutoff, signup):
                            continue
                        if len(selected) >= PER_CHANNEL or total + len(selected) >= TOTAL:
                            truncated = True
                            break
                        old = message.id <= age_boundary
                        if old and (old_count >= OLD_PER_CHANNEL or old_total + old_count >= OLD_TOTAL):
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
            lines.append(f"Total: {total} messages, including {old_total} older messages. Pinned posts, reaction-role "
                         "signups, onboarding chooser, Bot Logs, Neon Hall of Heroes, thread starters, and system posts are excluded. "
                         "Welcome history is excluded if no saved chooser can be verified. Roles, channels, "
                         "members, shared collectibles, normal server XP/tags and gift inventories are not reset.")
            if campaign is None:
                lines.append("Campaign saves and character sheets are not reset (text-only preview).")
            else:
                lines.append(f"**Campaign reset requested: {len(campaign)} saved campaign(s).** "
                             "Character sheets, campaign XP, credits, gear, and pending equipment trades reset. "
                             "Old campaign saves are archived privately. Shared collectibles are NOT reset.")
                if incomplete_scan:
                    lines.append("Campaign reset will wait until a later complete, uncapped text cleanup preview.")
            lines.append(f"Limits: {PER_CHANNEL}/channel, {TOTAL}/server; older posts: {OLD_PER_CHANNEL}/channel, "
                         f"{OLD_TOTAL}/server; history inspected: {SCAN - 1}/channel, {TOTAL_SCAN}/server. New posts never selected.")
            if total or campaign:
                code = secrets.token_hex(8)
                self.pending[guild.id] = Preview(guild.id, ctx.author.id, ctx.channel.id, code,
                                                 self.clock() + TTL, cutoff, tuple(plans), campaign, incomplete_scan,
                                                 target.id if target is not None else None)
                lines.append(f"To permanently delete only this selection within five minutes: `~cleanupserver apply {code}`")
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
            if preview.campaign is not None:
                try:
                    if preview.campaign_channel_id is not None:
                        target = campaign_channel(guild)
                        reserved, _ = await self._protections(guild)
                        if target.id != preview.campaign_channel_id or not channel_allowed(guild, target, reserved):
                            raise ValueError("Campaign channel changed.")
                        current = await asyncio.to_thread(snapshot_completed_campaign, self.campaign_db, guild.id, target.id)
                    else:
                        current = await asyncio.to_thread(snapshot_campaigns, self.campaign_db, guild.id)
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
                        reserved, signup = await self._protections(guild)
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
                        reserved, signup = await self._protections(guild)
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
                            reserved, signup = await self._protections(guild)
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
                        if preview.campaign_channel_id is not None:
                            target = campaign_channel(guild)
                            reserved, _ = await self._protections(guild)
                            if target.id != preview.campaign_channel_id or not channel_allowed(guild, target, reserved):
                                raise ValueError("Campaign channel changed.")
                            await asyncio.to_thread(
                                archive_completed_campaign, self.campaign_db, guild.id, target.id, preview.campaign
                            )
                            campaign_count = 1
                        else:
                            campaign_count = await asyncio.to_thread(
                                archive_campaigns, self.campaign_db, guild.id, preview.campaign
                            )
                        campaign_note = f"{campaign_count} campaign save(s) archived and reset. "
                    except (ValueError, OSError, TypeError, AttributeError, sqlite3.Error):
                        campaign_note = "Campaign saves changed or archive failed; campaign saves left untouched. "
            success = audit_action("server_cleanup_deleted", guild.id, actor_id=ctx.author.id, count=deleted)
            success = audit_action("server_cleanup_skipped", guild.id, actor_id=ctx.author.id, count=skipped) and success
            success = audit_action("server_cleanup_failed", guild.id, actor_id=ctx.author.id, count=failed) and success
            if campaign_count is not None:
                success = audit_action("server_cleanup_campaign_reset", guild.id, actor_id=ctx.author.id,
                                       count=campaign_count) and success
            await self._send(ctx, f"Cleanup complete: {deleted} deleted, {skipped} skipped, {failed} failed (selected {selected}). "
                                  + campaign_note
                                  + ("Stopped because protected data became unavailable. " if stopped else "")
                                  + ("Local audit could not be written. " if not success else "")
                                  + "Confirmation consumed; preview again to select any remaining messages.")


async def setup(bot):
    await bot.add_cog(ServerCleanupCog(bot))
