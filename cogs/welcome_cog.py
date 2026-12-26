import discord
from src.role_safety import safe_fun_role
from discord.ext import commands

from src.server_layout import configured_text_channel

COG_VERSION = "1.5"

WELCOME_LINES = {
    "Grimm": "Another soul joins us... Welcome, {member}.",
    "Bloom": "Yay! {member}, you're finally here! \U0001f389",
    "Curse": "Heh, {member} stumbled into our lair.",
    "default": "Welcome {member}!",
}

GOODBYE_LINES = {
    "Grimm": "Farewell, {member}. Don't get lost out there.",
    "Bloom": "Aww, {member} left the party. Come back soon!",
    "Curse": "Bye-bye {member}, thanks for the chaos.",
    "default": "Goodbye {member}.",
}


class WelcomeCog(commands.Cog):
    """Send welcome and goodbye messages and auto-assign roles. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _line(self, name: str, member: discord.Member, table: dict[str, str]) -> str:
        template = table.get(name, table["default"])
        return template.format(
            member=member.mention if "welcome" in template else member.display_name
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        role = discord.utils.get(guild.roles, name="Member")
        if safe_fun_role(guild, role):
            await member.add_roles(role)
        channel = (
            configured_text_channel(guild, "welcome", "general")
            or next(iter(guild.text_channels), None)
        )
        line = self._line(
            self.bot.user.name if self.bot.user else "default", member, WELCOME_LINES
        )
        if channel:
            await channel.send(line)
        try:
            await member.send(line)
        except discord.Forbidden:
            pass

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild = member.guild
        channel = (
            configured_text_channel(guild, "welcome", "general")
            or next(iter(guild.text_channels), None)
        )
        line = self._line(
            self.bot.user.name if self.bot.user else "default", member, GOODBYE_LINES
        )
        if channel:
            await channel.send(line)


async def setup(bot: commands.Bot):
    await bot.add_cog(WelcomeCog(bot))
