"""Expire and restore cosmetic nickname effects after restart."""
import logging

from discord.ext import commands, tasks

from src.nickname_effects import NicknameEffects

logger = logging.getLogger(__name__)


class NicknameCleanupCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.nicknames = NicknameEffects()

    async def cog_load(self):
        self.cleanup.start()

    def cog_unload(self):
        self.cleanup.cancel()

    @tasks.loop(minutes=1)
    async def cleanup(self):
        try:
            await self.nicknames.expire_due(self.bot)
        except Exception:
            logger.exception("Could not clean up expired cosmetic nicknames; will retry.")

    @cleanup.before_loop
    async def ready(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(NicknameCleanupCog(bot))
