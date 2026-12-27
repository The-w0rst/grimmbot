import asyncio
import logging

import discord
from discord.ext import commands
from src.durable_events import DurableEvents
from src.member_channels import member_readable, same_read_audience
from src.server_layout import configured_text_channel

COG_VERSION = "1.6"
logger = logging.getLogger(__name__)


class StarboardCog(commands.Cog):
    """Persist deduplication and only repost work-safe member-channel text."""

    def __init__(self, bot: commands.Bot, store=None):
        self.bot = bot
        self.threshold = 3
        self.store = store if store is not None else DurableEvents()

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if str(payload.emoji) != "\u2b50" or payload.guild_id is None:
            return
        channel = self.bot.get_channel(payload.channel_id)
        guild = getattr(channel, "guild", None)
        if guild is None or guild.id != payload.guild_id:
            return
        try:
            source = configured_text_channel(guild, "non-gooning", "non-gooning")
            unsafe = configured_text_channel(guild, "gooning", "gooning")
            destination = configured_text_channel(guild, "starboard", "starboard")
            # Only the exact designated safe channel; refuse ambiguous/private or broader readers.
            if (source is None or destination is None or channel.id != source.id
                    or source.id == destination.id or (unsafe is not None and source.id == unsafe.id)
                    or source.name.casefold() == "gooning" or source.is_nsfw()
                    or not member_readable(guild, source) or not member_readable(guild, destination)
                    or not same_read_audience(source, destination)):
                return
            source_perms = source.permissions_for(guild.me)
            target_perms = destination.permissions_for(guild.me)
            if not (source_perms.view_channel and source_perms.read_message_history
                    and target_perms.view_channel and target_perms.send_messages and target_perms.embed_links):
                return
            if await asyncio.to_thread(self.store.star_known, guild.id, payload.message_id):
                return
            message = await source.fetch_message(payload.message_id)
            if message.author.bot or not message.content.strip():
                return
            if not any(str(r.emoji) == "\u2b50" and r.count >= self.threshold for r in message.reactions):
                return
            if not await asyncio.to_thread(self.store.reserve_star, guild.id, source.id, message.id):
                return
        except (discord.HTTPException, OSError, ValueError) as error:
            logger.warning("Starboard source unavailable (%s).", type(error).__name__)
            return
        embed = discord.Embed(description=message.content[:4096], color=discord.Color.gold())
        embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        embed.timestamp = message.created_at
        try:
            posted = await destination.send(embed=embed, nonce=str(message.id),
                                            allowed_mentions=discord.AllowedMentions.none())
        except Exception as error:
            if isinstance(error, discord.HTTPException) and 400 <= error.status < 500 and error.status != 429:
                # Discord definitively rejected the POST; a later star can retry.
                await asyncio.to_thread(self.store.release_star, guild.id, message.id)
            # Ambiguous errors retain the reservation rather than risk double posting.
            logger.warning("Starboard post unavailable (%s).", type(error).__name__)
        else:
            await asyncio.to_thread(self.store.complete_star, guild.id, message.id, posted.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(StarboardCog(bot))
