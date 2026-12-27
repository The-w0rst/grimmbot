import os
import discord
from discord.ext import commands
from src.role_safety import safe_fun_role
from src.custom_emoji import character_emoji
from src.onboarding_picker import welcome_menu_link
from src.server_layout import configured_text_channel

COG_VERSION = "2.0"

WELCOME_LINES = {
    'grimm': "Welcome, {member}. I'm Grimm, the squad's teal reaper. Type `!help` if you need me.",
    'bloom': "Yay, {member}, you're here! I'm Bloom, your orange reaper. Try `*help`!",
    'curse': "Another mortal? Welcome, {member}. I'm Curse. Keep your paws off my sushi and try `?help`.",
}
STARTUP_LINES = {
    'grimm': 'Grimm reporting in. The crypt is open. `!help`',
    'bloom': 'Bloom is here! Welcome to the Goon Squad. `*help`',
    'curse': 'Curse is awake. Where is my sushi? `?help`',
}
GOODBYE_LINES = {
    'grimm': 'Farewell, {member}.',
    'bloom': 'Bye, {member}! Come back soon!',
    'curse': 'Later, {member}. More sushi for me.',
}


class WelcomeCog(commands.Cog):
    """Three visible greeters, one automatic role grant, no public Goon responses."""

    def __init__(self, bot):
        self.bot = bot
        self.persona = getattr(bot, 'squad_persona', '')
        self.greeted = set()

    def role_owner(self):
        profile = os.getenv("INSTALL_PROFILE", "Full squad").casefold()
        return {"grimm only": "grimm", "curse only": "curse", "bloom only": "bloom"}.get(profile, "bloom")

    def welcome_channel(self, guild):
        channel = configured_text_channel(guild, 'welcome', 'new-here')
        return channel if channel and channel.permissions_for(guild.me).send_messages else None

    def startup_channel(self, guild):
        channel = configured_text_channel(guild, 'bot-playground', 'bot-playground')
        return channel if channel and channel.permissions_for(guild.me).send_messages else None

    def greeting_line(self, guild, line):
        expression = "flower" if self.persona == "bloom" else "signature"
        return f"{line} {character_emoji(guild, self.persona, expression)}"

    async def send_line(self, channel, line):
        if channel:
            try:
                await channel.send(line, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_ready(self):
        if self.persona not in STARTUP_LINES:
            return
        for guild in self.bot.guilds:
            channel = self.startup_channel(guild)
            if channel and guild.id not in self.greeted:
                self.greeted.add(guild.id)
                await self.send_line(channel, self.greeting_line(guild, STARTUP_LINES[self.persona]))

    @commands.Cog.listener()
    async def on_member_join(self, member):
        if member.bot or self.persona not in WELCOME_LINES:
            return
        guild = member.guild
        if self.persona == self.role_owner():
            role = discord.utils.get(guild.roles, name='Member')
            if safe_fun_role(guild, role) and role not in member.roles:
                try:
                    await member.add_roles(role, reason='Goon Squad welcome')
                except discord.HTTPException:
                    pass
        channel = self.welcome_channel(guild)
        line = WELCOME_LINES[self.persona].format(member=member.display_name)
        if self.persona == self.role_owner():
            picker = await welcome_menu_link(guild, channel)
            if picker:
                line += f" Choose Goon (male), Goonet (female), or Neither at the optional [welcome role menu]({picker})."
        await self.send_line(channel, self.greeting_line(guild, line))

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        if not member.bot and self.persona in GOODBYE_LINES:
            line = GOODBYE_LINES[self.persona].format(member=member.display_name)
            await self.send_line(self.welcome_channel(member.guild), self.greeting_line(member.guild, line))


async def setup(bot):
    await bot.add_cog(WelcomeCog(bot))
