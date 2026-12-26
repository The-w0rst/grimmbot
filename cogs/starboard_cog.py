import discord
from discord.ext import commands

from src.server_layout import configured_text_channel

COG_VERSION = "1.5"


class StarboardCog(commands.Cog):
    """Save popular messages to a starboard channel. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.threshold = 3
        self.starboard_cache: set[int] = set()

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if str(payload.emoji) != "\u2b50":
            return
        if payload.message_id in self.starboard_cache:
            return
        channel = self.bot.get_channel(payload.channel_id)
        # Life updates are public; only repost from the designated work-safe member channel.
        if channel is None or getattr(channel, "guild", None) is None:
            return
        source = configured_text_channel(channel.guild, "non-gooning", "non-gooning")
        if source is None or channel.id != source.id:
            return
        message = await channel.fetch_message(payload.message_id)
        if message.author.bot:
            return
        if sum(
            1
            for r in message.reactions
            if str(r.emoji) == "\u2b50" and r.count >= self.threshold
        ):
            starboard = configured_text_channel(channel.guild, "starboard", "starboard")
            if not starboard:
                return
            embed = discord.Embed(
                description=message.content, color=discord.Color.gold()
            )
            embed.set_author(
                name=message.author.display_name,
                icon_url=message.author.display_avatar.url,
            )
            embed.timestamp = message.created_at
            await starboard.send(embed=embed)
            self.starboard_cache.add(payload.message_id)


async def setup(bot: commands.Bot):
    await bot.add_cog(StarboardCog(bot))
