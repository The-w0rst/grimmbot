import discord
from discord.ext import commands
from src.role_safety import role_allowed, privileged

COG_VERSION = "1.5"


class ReactionRolesCog(commands.Cog):
    """Self-assign roles via reactions. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.message_roles: dict[int, tuple[int, int]] = {}

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def reactrole(self, ctx, role: discord.Role, *, text: str):
        if not role_allowed(ctx.guild, ctx.author, role) or privileged(role):
            await ctx.send("Use a non-privileged role below your role and the bot role.")
            return
        msg = await ctx.send(text)
        await msg.add_reaction("\u2705")
        self.message_roles[msg.id] = (ctx.guild.id, role.id)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if payload.message_id not in self.message_roles or str(payload.emoji) != "\u2705":
            return
        guild_id, role_id = self.message_roles[payload.message_id]
        guild = self.bot.get_guild(payload.guild_id)
        member = payload.member
        if not guild or guild.id != guild_id or not member or member.bot:
            return
        role = guild.get_role(role_id)
        if role and role_allowed(guild, guild.me, role) and not privileged(role):
            await member.add_roles(role)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        if payload.message_id not in self.message_roles or str(payload.emoji) != "\u2705":
            return
        guild_id, role_id = self.message_roles[payload.message_id]
        guild = self.bot.get_guild(payload.guild_id)
        if not guild or guild.id != guild_id:
            return
        member = guild.get_member(payload.user_id)
        if not member or member.bot:
            return
        role = guild.get_role(role_id)
        if role and role_allowed(guild, guild.me, role) and not privileged(role):
            await member.remove_roles(role)


async def setup(bot: commands.Bot):
    await bot.add_cog(ReactionRolesCog(bot))
