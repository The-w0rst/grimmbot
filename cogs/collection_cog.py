"""API-free collectible gifts; each server and player has a separate collection."""
import asyncio
import sqlite3

import discord
from discord.ext import commands

from src.gift_schedule import GiftSchedule, COLLECTION_SOURCES


PAGE_SIZE = 10


class CollectionCog(commands.Cog):
    def __init__(self, bot, store=None):
        self.bot = bot
        self.store = store if store is not None else GiftSchedule()

    async def _allowed_channel(self, ctx):
        if ctx.guild is None or getattr(getattr(ctx, "channel", None), "name", "") not in {"bot-playground", "gooning"}:
            await ctx.send("Use gift collections and trades in Bot Playground or Gooning.")
            return False
        return True

    @commands.command()
    @commands.guild_only()
    @commands.cooldown(4, 30, commands.BucketType.user)
    async def collection(self, ctx, persona: str = "all", page: int = 1):
        """View your daily gift collection, optionally filter by character and page."""
        if not await self._allowed_channel(ctx):
            return
        persona = persona.casefold()
        if persona not in ("all", *COLLECTION_SOURCES) or page < 1:
            await ctx.send("Choose all, grimm, bloom, curse, cyber or owner, followed by a positive page number.")
            return
        if ctx.guild is None:
            await ctx.send("View your collection in a server.")
            return
        try:
            entries = await asyncio.to_thread(
                self.store.collection, ctx.guild.id, ctx.author.id, None if persona == "all" else persona
            )
        except (sqlite3.Error, OSError):
            await ctx.send("Your collection is temporarily unavailable.")
            return
        if not entries:
            await ctx.send("No collectible gifts here yet. Daily gifts from the squad will fill your collection.")
            return
        pages = (len(entries) + PAGE_SIZE - 1) // PAGE_SIZE
        if page > pages:
            await ctx.send(f"Choose a page from 1 to {pages}.")
            return
        total = sum(row[-1] for row in entries)
        lines = [f"**Your {persona} gift collection** - {total} gifts, {len(entries)} variants (page {page}/{pages})"]
        for character, item, rarity, good, code, count in entries[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]:
            mood = "Good" if good else "Mischievous"
            lines.append(f"• {character.title()}: {item[:65]} [{rarity.title()}, {mood}] ×{count} · `{code}`")
        await ctx.send("\n".join(lines), allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    @commands.guild_only()
    @commands.cooldown(2, 60, commands.BucketType.user)
    async def gifttrade(self, ctx, member: discord.Member, offered: str, requested: str):
        """Offer a one-for-one collectible trade using codes shared by both members."""
        if not await self._allowed_channel(ctx):
            return
        if member.bot or member.id == ctx.author.id or member.guild.id != ctx.guild.id:
            await ctx.send("Choose another human member in this server.")
            return
        if len(offered) != 16 or len(requested) != 16:
            await ctx.send("Use the 16-character item codes from your collections.")
            return
        try:
            offer = await asyncio.to_thread(
                self.store.offer_trade, ctx.guild.id, ctx.author.id, member.id, offered.lower(), requested.lower()
            )
        except (sqlite3.Error, OSError):
            await ctx.send("Trading is temporarily unavailable.")
            return
        if offer is None:
            await ctx.send("Offer unavailable. Check the shared codes, ownership, and pending offer limit (three).")
            return
        token, own, other = offer
        await ctx.send(
            f"Trade offer `{token}` for {member.display_name}: "
            f"{own[0]} [{own[1]}] for {other[0]} [{other[1]}]. "
            f"Only the recipient can run `!giftaccept {token}` or `!giftdecline {token}`; "
            f"the sender may run `!giftcancel {token}`. Expires in 24 hours. No items have moved.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def _resolve(self, ctx, token, action):
        if not await self._allowed_channel(ctx):
            return
        if len(token) != 12:
            await ctx.send("Enter a 12-character offer code.")
            return
        try:
            status = await asyncio.to_thread(
                self.store.resolve_trade, ctx.guild.id, ctx.author.id, token.lower(), action
            )
        except (sqlite3.Error, OSError):
            await ctx.send("Trading is temporarily unavailable.")
            return
        if status == "accepted":
            await ctx.send("Trade is accepted. Both gifts have exchanged owners; repeating this command does not move anything again.")
        else:
            await ctx.send(f"Trade status: {status}. No additional items were moved.")

    @commands.command()
    @commands.guild_only()
    async def giftaccept(self, ctx, token: str):
        """Accept a collectible trade offered to you."""
        await self._resolve(ctx, token, "accept")

    @commands.command()
    @commands.guild_only()
    async def giftdecline(self, ctx, token: str):
        """Decline a collectible trade offered to you."""
        await self._resolve(ctx, token, "decline")

    @commands.command()
    @commands.guild_only()
    async def giftcancel(self, ctx, token: str):
        """Cancel your pending collectible trade."""
        await self._resolve(ctx, token, "cancel")


async def setup(bot):
    await bot.add_cog(CollectionCog(bot))
