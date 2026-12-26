from src.command_routing import public_chatter_allowed
import json
import re
from pathlib import Path
import discord
from discord.ext import commands

COG_VERSION = "1.0"

COMMANDS_PATH = Path("config/custom_commands.json")


def load_commands() -> dict:
    if COMMANDS_PATH.exists():
        try:
            return json.loads(COMMANDS_PATH.read_text())
        except Exception:
            return {}
    return {}


def save_commands(data: dict) -> None:
    COMMANDS_PATH.write_text(json.dumps(data, indent=2))


class CustomCommandsCog(commands.Cog):
    """Admin defined simple commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.commands_map = load_commands()

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def addcmd(self, ctx, name: str, *, response: str):
        """Add a custom command."""
        if not re.fullmatch(r'[a-z0-9_-]{1,32}', name.lower()) or len(response) > 1000:
            await ctx.send("Choose a short, simple trigger and a response up to 1000 characters.")
            return
        per_guild = self.commands_map.setdefault(str(ctx.guild.id), {})
        if not isinstance(per_guild, dict):
            per_guild = self.commands_map[str(ctx.guild.id)] = {}
        per_guild[name.lower()] = response
        save_commands(self.commands_map)
        await ctx.send(f"Added custom command `{name}`.")

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def delcmd(self, ctx, name: str):
        """Delete a custom command."""
        per_guild = self.commands_map.get(str(ctx.guild.id), {})
        if isinstance(per_guild, dict) and name.lower() in per_guild:
            del per_guild[name.lower()]
            save_commands(self.commands_map)
            await ctx.send(f"Deleted `{name}`.")
        else:
            await ctx.send("No such command.")

    @commands.command()
    @commands.guild_only()
    async def listcmds(self, ctx):
        """List all custom commands."""
        per_guild = self.commands_map.get(str(ctx.guild.id), {})
        if isinstance(per_guild, dict) and per_guild:
            await ctx.send(", ".join(sorted(per_guild.keys())))
        else:
            await ctx.send("No custom commands set.")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not public_chatter_allowed(message):
            return
        if message.author.bot or not message.guild:
            return
        name = message.content.strip().lower()
        per_guild = self.commands_map.get(str(message.guild.id), {})
        if isinstance(per_guild, dict) and name in per_guild:
            await message.channel.send(per_guild[name], allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot):
    await bot.add_cog(CustomCommandsCog(bot))
