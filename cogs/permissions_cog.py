"""Show actual Discord capability availability in this server/channel."""
import os

import discord
from discord.ext import commands

from src.invite_permissions import BASIC_FLAGS, VOICE_FLAGS, MANAGEMENT_FLAGS, missing
from src.command_routing import admin_context
from src.intent_diagnostics import PERSONAS, active_flags, requested_flags, flag_row, feature_rows


class PermissionsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="permissions")
    @commands.guild_only()
    async def permissions(self, ctx):
        """Report real bot permissions and explain what may be unavailable."""
        member = ctx.guild.me
        channel_perms = ctx.channel.permissions_for(member)
        server_perms = member.guild_permissions
        role_assignment = missing(server_perms, ("manage_roles",))
        if not self.bot.intents.members:
            role_assignment.append("server_members_intent")
        chat = missing(channel_perms, BASIC_FLAGS)
        if not self.bot.intents.message_content:
            chat.append("message_content_intent")
        checks = [
            ("Chat and commands (this channel)", chat),
            ("Voice and DJ (server default)", missing(server_perms, VOICE_FLAGS)),
            ("Server setup", missing(server_perms, ("manage_channels", "manage_roles"))),
            ("Rename / configure welcome channel", missing(server_perms, ("manage_guild",))),
            ("Newcomer onboarding and role picker (prerequisites)", role_assignment),
            ("Owner-confirmed cleanup (server default)", missing(server_perms, ("view_channel", "read_message_history", "manage_messages"))),
            ("Moderation and roles", missing(server_perms, MANAGEMENT_FLAGS)),
        ]
        lines = ["**Goon Squad | Permission check**"]
        for name, absent in checks:
            result = "READY" if not absent else "LIMITED: " + ", ".join(absent)
            lines.append(f"• {name}: {result}")
        lines.extend([
            "Administrator: " + ("ON" if server_perms.administrator else "OFF"),
            "Message Content Intent: " + ("ON" if self.bot.intents.message_content else "OFF"),
            "Server Members Intent: " + ("ON" if self.bot.intents.members else "OFF"),
            "READY reports permission/intent prerequisites, not a verified Newcomer gate or working role hierarchy.",
            "Goon-side checks only. Bloom needs its own arrival/voice access. See ~intents for the squad intent plan.",
            "Managed access is sufficient for normal setup. Administrator is not required and bypasses channel overwrites.",
            "Newcomer onboarding needs verified setup; Goons/Goonets grant regular access directly. Legacy Member access stays until choice.",
            "Role assignment needs manageable roles and member intent. Setup previews safe positions/baseline fixes; unsafe roles block.",
            "Thirty cosmetic roles grant no extra permissions; actual channel access and unmanageable roles can still limit actions.",
            "AI needs credentials; Spotify links work without keys (optional catalog credentials). Voice needs FFmpeg and authorized audio.",
            "Cleanup is never automatic; only the server owner can preview and separately confirm exact eligible deletions.",
        ])
        await self._send_pages(ctx, lines)

    @commands.command(name="intents")
    @commands.guild_only()
    async def intents(self, ctx):
        """Private feature-by-feature Gateway intent diagnostic for the squad."""
        if not admin_context(ctx):
            return
        ready = getattr(self.bot, "is_ready", None)
        connected = bool(ready and ready())
        lines = [
            "**Goon Squad | Privileged intents**",
            "Goon reports its own Gateway configuration. Other bots: saved local requests only, not their live sessions.",
            "Run python install.py --doctor --online for read-only Portal verification of the selected profile.",
            "Intent prerequisites do not verify roles, channel access, member cache completeness, dependencies or full feature operation.",
        ]
        for base in PERSONAS:
            observed = active_flags(self.bot.intents) if base == "GOON" else requested_flags(base, os.environ)
            seen = base == "GOON" and connected
            lines.append(flag_row(base, observed, connected=seen))
            lines.extend(feature_rows(base, observed, connected=seen))
        await self._send_pages(ctx, lines)

    async def _send_pages(self, ctx, lines):
        page = ""
        for line in lines:
            if page and len(page) + len(line) + 1 > 1900:
                await ctx.send(page, allowed_mentions=discord.AllowedMentions.none())
                page = ""
            page += ("\n" if page else "") + line
        if page:
            await ctx.send(page, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(PermissionsCog(bot))
