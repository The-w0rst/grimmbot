"""Administrator-only, preview-first server setup commands."""
import asyncio
from dataclasses import dataclass
import secrets
import time

import discord
from discord.ext import commands

from src import server_layout

COG_VERSION = "1.0"


@dataclass
class Preview:
    owner_id: int
    token: str
    expires: float
    mode: str
    name: str | None
    template: dict
    plan: list


class ServerSetupCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.pending = {}
        self.locks = {}

    @commands.group(name="setupserver", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def setup_server(self, ctx):
        await ctx.send(
            "Use setupserver preview existing to add missing channels and roles, or "
            "setupserver preview fresh [server name] for a new server, or "
            "setupserver preview managed [server name] for role-based access. "
            "Use managed-clean to additionally archive unused default voice. "
            "Nothing changes until you confirm the preview."
        )

    @setup_server.command(name="preview")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def preview(self, ctx, mode: str = "existing", *, name: str | None = None):
        try:
            template = server_layout.read_template()
            plan = server_layout.plan_layout(ctx.guild, template, mode, name)
            missing = server_layout.missing_permissions(ctx.guild, plan)
        except (ValueError, OSError, KeyError) as exc:
            await ctx.send(f"Setup preview failed: {exc}")
            return
        token = secrets.token_hex(4)
        self.pending[ctx.guild.id] = Preview(
            ctx.author.id, token, time.monotonic() + 300, mode, name, template, plan
        )
        lines = [f"**Server setup preview ({mode}):**"]
        lines.extend(f"• {step.display()}" for step in plan)
        if not plan:
            lines.append("No changes needed; applying will save the channel mapping.")
        if mode in server_layout.MANAGED_MODES:
            lines.extend([
                "Managed mode replaces overrides only on listed template channels and moves them as shown.",
                "Staff is a moderation role; assign it manually only to trusted staff. No roles are assigned by setup.",
                "No channels are deleted; unrelated channels and existing role permissions are unchanged.",
                "Previous channel overrides and role/category positions are backed up locally before applying.",
            ])
        else:
            lines.extend([
                "Existing channels and roles will not be deleted, moved, or overwritten.",
                "New roles get no elevated permissions. Only newly created bot-log channels are private.",
            ])
        if missing:
            lines.append("Missing bot permissions: " + ", ".join(missing))
        lines.append(f"To apply this exact preview within five minutes: `{ctx.prefix}setupserver apply {token}`")
        chunk = ""
        for line in lines:
            if len(chunk) + len(line) + 1 > 1900:
                await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())
                chunk = ""
            chunk += ("\n" if chunk else "") + line
        if chunk:
            await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())

    @setup_server.command(name="apply")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def apply(self, ctx, token: str):
        lock = self.locks.setdefault(ctx.guild.id, asyncio.Lock())
        async with lock:
            preview = self.pending.get(ctx.guild.id)
            if (
                preview is None or preview.owner_id != ctx.author.id
                or preview.expires < time.monotonic()
                or not secrets.compare_digest(preview.token, token)
            ):
                await ctx.send("No matching preview. Ask for a new preview first.")
                return
            self.pending.pop(ctx.guild.id, None)
            completed = []
            try:
                template = server_layout.read_template()
                current = server_layout.plan_layout(ctx.guild, template, preview.mode, preview.name)
                if template != preview.template or current != preview.plan:
                    await ctx.send("The server or template changed. Preview again before applying.")
                    return
                missing = server_layout.missing_permissions(ctx.guild, current)
                if missing:
                    await ctx.send("Missing bot permissions: " + ", ".join(missing))
                    return
                if preview.mode in server_layout.MANAGED_MODES and current:
                    server_layout.backup_access(ctx.guild, current)
                created = await server_layout.apply_layout(
                    ctx.guild, current, f"Server setup approved by {ctx.author.id}", completed
                )
                server_layout.save_state(
                    ctx.guild.id, server_layout.capture_layout(ctx.guild, template, created)
                )
            except (discord.HTTPException, ValueError, OSError, KeyError) as exc:
                summary = "\n".join(completed) or "No changes applied."
                await ctx.send(f"Setup stopped: {exc}\nCompleted actions:\n{summary}\nPreview again to continue.")
                return
            summary = "\n".join(completed) or "Everything already exists."
            await ctx.send(f"Setup complete.\n{summary}", allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(ServerSetupCog(bot))
