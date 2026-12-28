import discord
from discord.ext import commands

from src.command_routing import private_logs
from src import cleanup_receipts

COG_VERSION = "1.6"


class LoggingCog(commands.Cog):
    """Log joins, leaves, and message edits/deletes. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _log(self, guild: discord.Guild, text: str, source=None):
        channel = private_logs(guild)
        if channel is not None and (source is None or source.id != channel.id):
            await channel.send(text, allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        await self._log(member.guild, f"Member joined: {member.display_name}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        await self._log(member.guild, f"Member left: {member.display_name}")

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.guild and not cleanup_receipts.consume(self.bot, message.guild.id, message.channel.id, message.id):
            await self._log(
                message.guild,
                f"Message deleted in {message.channel}: {message.author.display_name} (content not retained)",
                source=message.channel,
            )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.guild and before.content != after.content:
            await self._log(
                before.guild,
                f"Message edited in {before.channel}: {before.author.display_name} (content not retained)",
                source=before.channel,
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(LoggingCog(bot))
