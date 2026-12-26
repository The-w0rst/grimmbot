"""Show actual Discord capability availability in this server/channel."""
import discord
from discord.ext import commands

from src.invite_permissions import BASIC_FLAGS, VOICE_FLAGS, MANAGEMENT_FLAGS, missing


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
        checks = [
            ("Chat and commands (this channel)", missing(channel_perms, BASIC_FLAGS)),
            ("Voice and DJ (server default)", missing(server_perms, VOICE_FLAGS)),
            ("Server setup", missing(server_perms, ("manage_channels", "manage_roles", "manage_guild"))),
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
            "AI and Spotify features also need their own credentials; voice needs FFmpeg.",
            "Channel overwrites and role hierarchy may restrict even a manager; "
            "member event features need the Server Members Intent in the Developer Portal.",
        ])
        await ctx.send("\n".join(lines), allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(PermissionsCog(bot))
