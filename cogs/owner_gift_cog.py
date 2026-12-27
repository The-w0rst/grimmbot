"""Owner-only custom gifts, isolated to the existing Goon administration channel."""
import asyncio
import sqlite3

import discord
from discord.ext import commands

from src.activity_logger import audit_action, audit_note
from src.command_routing import admin_context
from src.gift_schedule import GiftSchedule, RARITIES


def server_owner_only(ctx):
    guild = getattr(ctx, "guild", None)
    author = getattr(ctx, "author", None)
    return bool(guild and author and not getattr(author, "bot", False) and author.id == guild.owner_id)


class OwnerGiftCog(commands.Cog):
    def __init__(self, bot, store=None):
        self.bot = bot
        self.store = store if store is not None else GiftSchedule()

    @commands.command(usage="<member> <common|rare|legendary> <item name>")
    @commands.guild_only()
    @commands.check(server_owner_only)
    @commands.cooldown(5, 60, commands.BucketType.guild)
    async def giftgrant(self, ctx, member: discord.Member, rarity: str, *, item: str):
        """Server owner only: award a custom collectible without changing roles or daily gifts."""
        if not server_owner_only(ctx) or not admin_context(ctx):
            return
        if member.bot or member.guild.id != ctx.guild.id:
            await ctx.send("Choose a human member of this server.")
            return
        item, rarity = item.strip(), rarity.casefold()
        if not item or len(item) > 65 or not item.isprintable() or rarity not in RARITIES:
            await ctx.send("Choose common, rare or legendary and a printable item name up to 65 characters.")
            return
        try:
            granted = await asyncio.to_thread(
                self.store.grant_owner, ctx.guild.id, member.id, ctx.message.id, item, rarity
            )
        except (sqlite3.Error, OSError, ValueError):
            await ctx.send("Custom gift unavailable; no gift was confirmed.")
            return
        if not granted:
            await ctx.send("This grant was already recorded; no additional gift was added.")
            return
        audited = audit_action("owner_gift_granted", ctx.guild.id, actor_id=ctx.author.id,
                               target_id=member.id, message_id=ctx.message.id, count=1)
        await ctx.send(
            f"Granted {discord.utils.escape_markdown(item)} [{rarity.title()}] to {member.display_name}. "
            "They can see it under the owner collection filter." + audit_note(audited),
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot):
    await bot.add_cog(OwnerGiftCog(bot))
