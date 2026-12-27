import asyncio
import re

import discord
from discord.ext import commands
from src.guild_data import GuildData, archive_legacy_tags

COG_VERSION = "1.1"


class TagCog(commands.Cog):
    """Store and retrieve private per-server text snippets."""

    def __init__(self, bot: commands.Bot, data=None, legacy_path=None):
        self.bot = bot
        self.data = data if data is not None else GuildData()
        if legacy_path is None:
            archive_legacy_tags()
        else:
            archive_legacy_tags(legacy_path)

    @commands.group(invoke_without_command=True)
    @commands.guild_only()
    async def tag(self, ctx, name: str | None = None):
        """Retrieve a tag in this server or show usage."""
        if not name:
            await ctx.send("Use `tag list` or `tag save <name> <text>`.")
            return
        text = await asyncio.to_thread(self.data.get_tag, ctx.guild.id, name)
        if text is not None:
            await ctx.send(text, allowed_mentions=discord.AllowedMentions.none())
        else:
            await ctx.send("Tag not found.")

    @tag.command(name="save")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def tag_save(self, ctx, name: str, *, content: str):
        """Save or replace a tag in this server."""
        if not re.fullmatch(r"[a-z0-9_-]{1,64}", name.lower()) or not content or len(content) > 1900:
            await ctx.send("Choose a simple tag name (up to 64 characters) and text up to 1900 characters.")
            return
        await asyncio.to_thread(self.data.set_tag, ctx.guild.id, name, content)
        await ctx.send(f"Saved tag `{name}`.")

    @tag.command(name="delete")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def tag_delete(self, ctx, name: str):
        """Delete a tag from this server."""
        if await asyncio.to_thread(self.data.delete_tag, ctx.guild.id, name):
            await ctx.send(f"Deleted tag `{name}`.")
        else:
            await ctx.send("Tag not found.")

    @tag.command(name="list")
    @commands.guild_only()
    async def tag_list(self, ctx):
        """List available tags in this server."""
        names = await asyncio.to_thread(self.data.list_tags, ctx.guild.id)
        if not names:
            await ctx.send("No tags saved.")
            return
        page = ""
        for name in names:
            candidate = f"{page}, {name}" if page else name
            if len(candidate) > 1900:
                await ctx.send(page)
                page = name
            else:
                page = candidate
        if page:
            await ctx.send(page)


async def setup(bot: commands.Bot):
    await bot.add_cog(TagCog(bot))
