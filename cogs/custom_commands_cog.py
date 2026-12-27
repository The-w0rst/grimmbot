from src.command_routing import public_chatter_allowed, standalone_commands, shared_commands, command_names, PREFIX_PERSONA, ROOT
from src.custom_trigger import trigger_name
import json
import os
import re
from pathlib import Path
import discord
from discord.ext import commands

COG_VERSION = "1.0"

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
COMMANDS_PATH = CONFIG_DIR / "custom_commands.local.json"
LEGACY_COMMANDS_PATH = CONFIG_DIR / "custom_commands.json"


def load_commands() -> dict:
    path = COMMANDS_PATH if COMMANDS_PATH.exists() else LEGACY_COMMANDS_PATH
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise RuntimeError("Custom command file could not be read; original was preserved.") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Custom command file is invalid; original was preserved.")
    # Legacy data already uses guild IDs. Keep every entry in the private
    # copy, but never serve unscoped entries as commands in another guild.
    if path == LEGACY_COMMANDS_PATH:
        save_commands(data)
    return data


def save_commands(data: dict) -> None:
    COMMANDS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = COMMANDS_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name != "nt":
        temporary.chmod(0o600)
    temporary.replace(COMMANDS_PATH)


class CustomCommandsCog(commands.Cog):
    """Admin defined simple commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.commands_map = load_commands()

    def reserved(self, name):
        # Avoid shadowing even commands owned by a different persona, including aliases.
        builtin = set(shared_commands("goon")) | command_names(ROOT / "goon_bot.py", "bot")
        for persona in PREFIX_PERSONA.values():
            builtin.update(standalone_commands(persona))
            builtin.update(shared_commands(persona))
        return name in builtin or bool(self.bot and self.bot.get_command(name))

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def addcmd(self, ctx, name: str, *, response: str):
        """Add a custom command."""
        if not re.fullmatch(r'[a-z0-9_-]{1,32}', name.lower()) or not response.strip() or len(response) > 1000:
            await ctx.send("Choose a short, simple trigger and a response up to 1000 characters.")
            return
        if self.reserved(name.lower()):
            await ctx.send("That name is reserved for a built-in squad command.")
            return
        per_guild = self.commands_map.setdefault(str(ctx.guild.id), {})
        if not isinstance(per_guild, dict):
            per_guild = self.commands_map[str(ctx.guild.id)] = {}
        per_guild[name.lower()] = response
        save_commands(self.commands_map)
        await ctx.send(f"Added custom command `{name}`. Type `?{name.lower()}` or `{name.lower()}` alone to trigger it.")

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
        names = sorted(name for name, response in per_guild.items()
                       if trigger_name(name) == name and isinstance(response, str)) if isinstance(per_guild, dict) else []
        if not names:
            await ctx.send("No custom commands set.")
            return
        page = "Type these names alone or with a ? prefix (legacy built-in names are bare-text only):"
        for name in names:
            next_line = f"\n`{name}`"
            if len(page) + len(next_line) > 1900:
                await ctx.send(page)
                page = ""
            page += next_line
        if page:
            await ctx.send(page)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not public_chatter_allowed(message, allow_custom=True):
            return
        if message.author.bot or not message.guild:
            return
        name = trigger_name(message.content)
        if name is None or (message.content.strip().startswith("?") and self.reserved(name)):
            return
        per_guild = self.commands_map.get(str(message.guild.id), {})
        if isinstance(per_guild, dict) and isinstance(per_guild.get(name), str):
            await message.channel.send(per_guild[name], allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot):
    await bot.add_cog(CustomCommandsCog(bot))
