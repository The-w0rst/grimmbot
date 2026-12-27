import discord
from discord.ext import commands

from src.activity_logger import audit_action, audit_note
from src.role_safety import role_allowed, target_allowed

COG_VERSION = "1.1"


def can_manage_role(ctx, role):
    return ctx.guild is not None and ctx.guild.id == role.guild.id and role_allowed(ctx.guild, ctx.author, role)


def can_manage_member(ctx, member, role):
    return can_manage_role(ctx, role) and ctx.guild.id == member.guild.id and target_allowed(ctx.guild, ctx.author, member)


class RoleManagementCog(commands.Cog):
    """Commands for managing roles with private server-specific audit entries."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def createrole(self, ctx, name: str, color: discord.Color | None = None):
        """Create a role (quote multi-word names)."""
        name = name.strip()
        if not 1 <= len(name) <= 100:
            await ctx.send("Choose a role name from 1 to 100 characters.")
            return
        try:
            role = await ctx.guild.create_role(name=name, colour=color or discord.Color.default(), reason=f"Goon role creation by {ctx.author.id}")
        except discord.HTTPException:
            await ctx.send("Discord declined role creation.")
            return
        audited = audit_action("role_created", ctx.guild.id, actor_id=ctx.author.id, role_id=role.id)
        await ctx.send(f"Role `{name}` created." + audit_note(audited))

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def deleterole(self, ctx, role: discord.Role):
        """Delete a role below your and Goon's role hierarchy."""
        if not can_manage_role(ctx, role):
            await ctx.send("You or the bot cannot manage this role.")
            return
        try:
            await role.delete(reason=f"Goon role deletion by {ctx.author.id}")
        except discord.HTTPException:
            await ctx.send("Discord declined role deletion.")
            return
        audited = audit_action("role_deleted", ctx.guild.id, actor_id=ctx.author.id, role_id=role.id)
        await ctx.send(f"Deleted role {role.name}." + audit_note(audited))

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def giverole(self, ctx, member: discord.Member, role: discord.Role):
        """Give a member a role if the role and member hierarchy permits it."""
        if not can_manage_member(ctx, member, role):
            await ctx.send("Role hierarchy prevents this change.")
            return
        try:
            await member.add_roles(role, reason=f"Goon role grant by {ctx.author.id}")
        except discord.HTTPException:
            await ctx.send("Discord declined role assignment.")
            return
        audited = audit_action("role_granted", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id, role_id=role.id)
        await ctx.send(f"Gave {role.name} to {member.display_name}." + audit_note(audited))

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def removerole(self, ctx, member: discord.Member, role: discord.Role):
        """Remove a member's role if the role and member hierarchy permits it."""
        if not can_manage_member(ctx, member, role):
            await ctx.send("Role hierarchy prevents this change.")
            return
        try:
            await member.remove_roles(role, reason=f"Goon role removal by {ctx.author.id}")
        except discord.HTTPException:
            await ctx.send("Discord declined role removal.")
            return
        audited = audit_action("role_removed", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id, role_id=role.id)
        await ctx.send(f"Removed {role.name} from {member.display_name}." + audit_note(audited))


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleManagementCog(bot))
