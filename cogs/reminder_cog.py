import asyncio
import logging
import time

import discord
from discord.ext import commands, tasks
from src.durable_events import DurableEvents

COG_VERSION = "1.6"
logger = logging.getLogger(__name__)
MAX_DELAY = 30 * 24 * 60 * 60


class ReminderCog(commands.Cog):
    """Persistent, private reminders and timers."""

    def __init__(self, bot: commands.Bot, store=None, clock=time.time):
        self.bot = bot
        self.store = store if store is not None else DurableEvents()
        self.clock = clock

    async def cog_load(self):
        self.reminder_loop.start()

    def cog_unload(self):
        self.reminder_loop.cancel()

    @commands.command(name="remindme")
    @commands.guild_only()
    async def remindme(self, ctx, seconds: int, *, text: str):
        """Schedule a private DM after 1 second to 30 days (enable server DMs)."""
        if not 1 <= seconds <= MAX_DELAY or not text.strip() or len(text) > 1500:
            await ctx.send("Use 1–2592000 seconds and reminder text up to 1500 characters.")
            return
        due = self.clock() + seconds
        ident = await asyncio.to_thread(self.store.schedule, ctx.guild.id, ctx.author.id, text, due)
        if ident is None:
            await ctx.send("You already have 10 pending reminders. Cancel one or wait for delivery.")
            return
        await ctx.send(f"Reminder scheduled for <t:{int(due)}:R>. I'll DM you privately; please allow DMs. "
                       "Use `*reminders` to manage pending reminders.")

    @commands.command(name="reminders")
    @commands.guild_only()
    async def reminders(self, ctx):
        """Show only your own reminder IDs and schedule from this server via DM."""
        rows = await asyncio.to_thread(self.store.reminders_for, ctx.guild.id, ctx.author.id)
        if not rows:
            await ctx.send("You have no reminders from this server.")
            return
        lines = [f"`{ident}` <t:{int(due)}:f> — {'Delivery failed' if failed else 'Pending'}"
                 for ident, due, failed in rows]
        # Schedules and IDs, like reminder text, are private.
        try:
            for offset in range(0, len(lines), 20):
                await ctx.author.send("Your reminders from this server:\n" + "\n".join(lines[offset:offset + 20]),
                                      allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            await ctx.send("I couldn't DM your reminder list. Enable DMs and try again.")
            return
        await ctx.send("I sent your reminder list privately.")

    @commands.command(name="cancelreminder")
    @commands.guild_only()
    async def cancelreminder(self, ctx, ident: str):
        """Cancel your own reminder from the current server by ID."""
        cancelled = await asyncio.to_thread(self.store.cancel, ctx.guild.id, ctx.author.id, ident, self.clock())
        await ctx.send("Reminder cancelled." if cancelled else "No cancellable reminder with that ID in this server.")

    async def deliver_due(self, limit=20):
        """Claim due work atomically. Reclaim an interrupted delivery after its lease expires."""
        for _ in range(limit):
            reminder = await asyncio.to_thread(self.store.claim_due, self.clock())
            if reminder is None:
                return
            try:
                guild = self.bot.get_guild(reminder.guild_id)
                if guild is None:
                    raise LookupError("Server unavailable")
                member = guild.get_member(reminder.user_id)
                if member is None:
                    member = await guild.fetch_member(reminder.user_id)
                # A stable nonce provides Discord's recent-send deduplication.
                await member.send(f"Reminder: {reminder.text}", nonce=reminder.id,
                                  allowed_mentions=discord.AllowedMentions.none())
            except Exception as error:
                # Never fall back to a public channel or log the reminder's text.
                logger.warning("Private reminder delivery failed (%s); will retry within the limit.", type(error).__name__)
                await asyncio.to_thread(self.store.retry, reminder, self.clock())
            else:
                await asyncio.to_thread(self.store.complete, reminder)

    @tasks.loop(seconds=5)
    async def reminder_loop(self):
        try:
            await self.deliver_due()
        except Exception as error:
            # A temporary store outage must not kill the scheduler.
            logger.error("Reminder worker error (%s).", type(error).__name__)

    @reminder_loop.before_loop
    async def wait_for_connection(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(ReminderCog(bot))
