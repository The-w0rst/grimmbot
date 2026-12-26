from discord.ext import commands, tasks

from src.server_layout import configured_text_channel, read_template

COG_VERSION = "1.5"


class AnnouncementCog(commands.Cog):
    """Send periodic announcements and list server layout. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.announcement_loop.start()

    async def cog_unload(self):
        self.announcement_loop.cancel()

    @tasks.loop(hours=12)
    async def announcement_loop(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            channel = configured_text_channel(guild, "gooning", "gooning")
            if channel:
                await channel.send(
                    "Stay chaotic, Goons and Goonets! Check #non-gooning for chill chats."
                )

    @commands.command(name="serverlayout")
    async def server_info(self, ctx):
        """Display configured server roles and categories."""
        template = read_template()
        role_list = ", ".join(template["roles"])
        category_lines = [
            f"{cat}: {', '.join(ch['name'] for ch in chs)}"
            for cat, chs in template["categories"].items()
        ]
        categories = "\n".join(category_lines)
        await ctx.send(f"**Roles**: {role_list}\n**Categories**:\n{categories}")


async def setup(bot: commands.Bot):
    await bot.add_cog(AnnouncementCog(bot))
