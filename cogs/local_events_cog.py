"""Opt-in, bounded, API-free character events for a member-safe playground."""

import asyncio
import logging
import time

import discord
from discord.ext import commands, tasks

from src.custom_emoji import character_line
from src.local_events import CHALLENGES, LocalEventStore, challenge_index
from src.member_channels import ordinary_roles
from src.role_safety import privileged
from src.server_layout import configured_text_channel

logger = logging.getLogger(__name__)


def event_channel(guild):
    """Fail closed if the member-safe #bot-playground is missing or repurposed."""
    channel = configured_text_channel(guild, "bot-playground", "bot-playground")
    if channel is None or guild.me is None or getattr(channel.guild, "id", None) != guild.id:
        return None
    if channel.type != discord.ChannelType.text or channel.name.casefold() != "bot-playground":
        return None
    if sum(c.name.casefold() == "bot-playground" for c in guild.text_channels) != 1:
        return None
    category = channel.category
    if category is not None and category.name.casefold() != "side quests":
        return None
    if channel.is_nsfw() or (category is not None and category.is_nsfw()):
        return None
    for key in ("bot-logs", "royalty-chat"):
        private_channel = configured_text_channel(guild, key, key)
        if private_channel is not None and private_channel.id == channel.id:
            return None
    bot_perms = channel.permissions_for(guild.me)
    if not (bot_perms.view_channel and bot_perms.send_messages):
        return None
    for role in ordinary_roles(guild):
        if privileged(role):
            continue
        perms = channel.permissions_for(role)
        if perms.view_channel and perms.read_message_history and perms.send_messages:
            return channel
    return None


def event_text(guild, challenge, *, closes_at=None, preview=False):
    header = "**Event preview** (no state changed)" if preview else "**Daily local event**"
    options = "\n".join(f"{letter}. {option}" for letter, option in zip("ABC", challenge.choices))
    footer = "Opt in with `!event join A`, `B`, or `C`. One choice each; fun points only."
    if closes_at is not None:
        footer += f" Closes <t:{int(closes_at)}:R>."
    line = (f"{header} — {challenge.persona.title()}: **{challenge.title}**\n"
            f"{challenge.prompt}\n{options}\n{footer}")
    return character_line(guild, challenge.persona, line)


class LocalEventsCog(commands.Cog):
    """Optional daily mini challenges run entirely on the local installation."""

    def __init__(self, bot, store=None, clock=time.time):
        self.bot = bot
        self.store = store if store is not None else LocalEventStore()
        self.clock = clock
        self._locks = {}

    def _lock(self, guild_id):
        return self._locks.setdefault(guild_id, asyncio.Lock())

    async def cog_load(self):
        # Grimm owns the event loop. Durable claims provide a second guard
        # against duplicate announcements even if there are two processes.
        if getattr(self.bot, "squad_persona", "grimm") == "grimm" and not getattr(self.bot, "is_squad_supervisor", False):
            self.event_loop.start()

    def cog_unload(self):
        self.event_loop.cancel()

    async def _send(self, target, text):
        await target.send(text, allowed_mentions=discord.AllowedMentions.none())

    async def _playground(self, ctx):
        channel = event_channel(ctx.guild) if ctx.guild else None
        if channel is None or ctx.channel.id != channel.id or getattr(ctx.author, "bot", False):
            if not getattr(ctx.author, "bot", False):
                await self._send(ctx, "Local events are only available in a member-safe #bot-playground.")
            return None
        perms = channel.permissions_for(ctx.author)
        if not (perms.view_channel and perms.send_messages and perms.read_message_history):
            await self._send(ctx, "You need normal member access to #bot-playground to play.")
            return None
        return channel

    @staticmethod
    def _admin(ctx):
        return bool(ctx.guild and not getattr(ctx.author, "bot", False)
                    and getattr(getattr(ctx.author, "guild_permissions", None), "administrator", False))

    @commands.group(name="event", aliases=["events"], invoke_without_command=True)
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def event(self, ctx):
        """View the current daily challenge. Play only in #bot-playground."""
        channel = await self._playground(ctx)
        if channel is None:
            return
        settings = await asyncio.to_thread(self.store.settings, ctx.guild.id)
        if not settings.enabled:
            await self._send(ctx, "Local events are off for this server. An administrator can opt in with `!event enable`.")
            return
        current = await asyncio.to_thread(self.store.current, ctx.guild.id, channel.id, self.clock())
        if current is None:
            await self._send(ctx, "No active challenge yet. The next scheduled event will appear here when due.")
            return
        await self._send(ctx, event_text(ctx.guild, current.challenge, closes_at=current.closes_at))

    @event.command(name="join")
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def join(self, ctx, choice: str = ""):
        """Opt in once to the active challenge by selecting A, B, or C."""
        channel = await self._playground(ctx)
        if channel is None:
            return
        choice = choice.strip().upper()
        if choice not in ("A", "B", "C"):
            await self._send(ctx, "Choose `!event join A`, `B`, or `C`. Use `!event` to view the challenge.")
            return
        async with self._lock(ctx.guild.id):
            current = await asyncio.to_thread(self.store.current, ctx.guild.id, channel.id, self.clock())
            if current is None:
                await self._send(ctx, "There is no active local event right now.")
                return
            result = await asyncio.to_thread(
                self.store.participate, ctx.guild.id, channel.id, current.number,
                ctx.author.id, "ABC".index(choice), self.clock(),
            )
            if result is None:
                await self._send(ctx, "That challenge closed before your choice could be recorded.")
            elif not result.accepted:
                await self._send(ctx, "You've already joined this challenge. Come back for the next one!")
            else:
                await self._send(ctx, character_line(
                    ctx.guild, current.challenge.persona,
                    f"{result.outcome} +{result.points} fun points. Your total here: {result.total}.",
                ))

    @event.command(name="score")
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def score(self, ctx):
        """See only your own local event fun points for this server."""
        if await self._playground(ctx) is None:
            return
        points, played = await asyncio.to_thread(self.store.score, ctx.guild.id, ctx.author.id)
        await self._send(ctx, f"Your local event score here: {points} fun points across {played} challenges. "
                         "These are just for fun, not roles or access.")

    @event.command(name="enable")
    @commands.has_guild_permissions(administrator=True)
    async def enable(self, ctx):
        """Opt this server into at most one local challenge per 24 hours."""
        if not self._admin(ctx):
            return
        async with self._lock(ctx.guild.id):
            channel = event_channel(ctx.guild)
            if channel is None:
                await self._send(ctx, "Enable refused: configure a member-writable, non-NSFW #bot-playground first.")
                return
            settings = await asyncio.to_thread(self.store.enable, ctx.guild.id, self.clock())
        if settings.next_due <= self.clock():
            timing = "The first eligible challenge will arrive within the next scheduler check."
        else:
            timing = f"The next eligible challenge is <t:{int(settings.next_due)}:R>."
        await self._send(ctx, f"Local events enabled in #bot-playground only. {timing} "
                         "No pings, roles, or permission changes. Disable with `!event disable`.")

    @event.command(name="disable")
    @commands.has_guild_permissions(administrator=True)
    async def disable(self, ctx):
        """Disable this server's scheduled local events and close its current event."""
        if not self._admin(ctx):
            return
        async with self._lock(ctx.guild.id):
            await asyncio.to_thread(self.store.disable, ctx.guild.id)
        await self._send(ctx, "Local events disabled and current challenge closed. Scores are retained. No future event posts.")

    @event.command(name="preview")
    @commands.has_guild_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.guild)
    async def preview(self, ctx):
        """Preview the next scheduled challenge in #bot-playground without starting it."""
        if not self._admin(ctx) or await self._playground(ctx) is None:
            return
        settings = await asyncio.to_thread(self.store.settings, ctx.guild.id)
        challenge = CHALLENGES[challenge_index(ctx.guild.id, settings.number + 1)]
        await self._send(ctx, event_text(ctx.guild, challenge, preview=True))

    async def deliver_due(self):
        """Post at most one event per enabled guild; never write to an alternate channel."""
        for guild in tuple(self.bot.guilds):
            try:
                async with self._lock(guild.id):
                    settings = await asyncio.to_thread(self.store.settings, guild.id)
                    if not settings.enabled or self.clock() < settings.next_due:
                        continue
                    channel = event_channel(guild)
                    if channel is None:
                        continue
                    event = await asyncio.to_thread(self.store.claim, guild.id, channel.id, self.clock())
                    if event is None:
                        continue
                    # Resolve again after the durable claim in case a concurrent
                    # Discord access update repurposed or revoked the channel.
                    target = event_channel(guild)
                    if target is None or target.id != event.channel_id:
                        continue
                    if await asyncio.to_thread(self.store.current, guild.id, target.id, self.clock()) != event:
                        continue
                    # A final, synchronous access check directly before the send.
                    target = event_channel(guild)
                    if target is not None and target.id == event.channel_id:
                        await self._send(target, event_text(guild, event.challenge, closes_at=event.closes_at))
            except Exception as exc:
                # If Discord accepted the send before a disconnect, retrying
                # could duplicate it. Keep the claim and skip until next day.
                logger.warning("Local event delivery failed (%s); no duplicate retry.", type(exc).__name__)

    @tasks.loop(seconds=60)
    async def event_loop(self):
        try:
            await self.deliver_due()
        except Exception as exc:
            logger.warning("Local event scheduler error (%s).", type(exc).__name__)

    @event_loop.before_loop
    async def wait_for_connection(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(LocalEventsCog(bot))
