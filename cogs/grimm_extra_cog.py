import discord
from discord.ext import commands


import grimm_utils
from src.permissions import apply_cooldown
from src.persona_responses import ResponsePool
from src.custom_emoji import send_character

COG_VERSION = "1.5"


class GrimmExtraCog(commands.Cog):
    """Additional utilities and fun commands for Grimm. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.responses = ResponsePool()

    @commands.command()
    @apply_cooldown("gloom")
    async def gloom(self, ctx):
        """Check Grimm's current gloom level."""
        level = grimm_utils.gloom_level()
        if level >= 70:
            mood = "The shadows gather. Grimm is pleased."
        elif level >= 40:
            mood = "Decently gloomy. Could be worse."
        else:
            mood = "Too bright for Grimm's taste."
        await send_character(ctx, "grimm", f"Gloom level: {level}/100. {mood}", "gloom")

    @commands.command()
    async def lament(self, ctx):
        """Share one of Grimm's gloomy laments."""
        await send_character(ctx, "grimm", self.responses.choose("lament", grimm_utils.LAMENTS), "gloom")

    @commands.command()
    async def bonk(self, ctx, member: discord.Member | None = None):
        """Bonk a member with Grimm's trusty femur."""
        member = member or ctx.author
        lines = [
            "*bonks {name} on the head with a femur*",
            "*gently taps {name} with the emergency bone of judgment*",
            "*deploys a tiny skeletal bonk against {name}'s questionable decisions*",
            "*bonks {name} and politely files the incident under bone business*",
        ]
        line = self.responses.choose("bonk", lines).format(name=member.display_name)
        await send_character(ctx, "grimm", line)

    @commands.command(name="inventory")
    async def show_inventory(self, ctx):
        """Display a random item from Grimm's stash."""
        item = self.responses.choose("inventory", grimm_utils.INVENTORY_ITEMS)
        await send_character(ctx, "grimm", f"Grimm hands you {item}.")


async def setup(bot: commands.Bot):
    await bot.add_cog(GrimmExtraCog(bot))
