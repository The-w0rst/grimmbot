"""Administrator-only, preview-first server setup commands."""
import asyncio
from dataclasses import dataclass, replace
import secrets
import sqlite3
import time

import discord
from discord.ext import commands

from src import server_layout, arrival_gate, setup_role_style
from src.onboarding_picker import PickerError, PickerPlan, PickerService

COG_VERSION = "1.0"


@dataclass
class Preview:
    owner_id: int
    token: str
    expires: float
    mode: str
    name: str | None
    template: dict
    plan: list
    picker_plan: PickerPlan | None = None
    gate_plan: arrival_gate.GatePlan | None = None
    colour_plan: setup_role_style.ColourPlan | None = None


async def send_lines(ctx, lines):
    """Send complete preview/confirmation/result lines within Discord's limit."""
    chunk = ""
    for line in lines:
        for part in (line[i:i + 1800] for i in range(0, max(len(line), 1), 1800)):
            if chunk and len(chunk) + len(part) + 1 > 1900:
                await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())
                chunk = ""
            chunk += ("\n" if chunk else "") + part
    if chunk:
        await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())


def check_repair_actor(guild, author, gate_plan):
    if gate_plan is None or gate_plan.repair is None or not gate_plan.repair.moved or author.id == guild.owner_id:
        return gate_plan
    top = next((row[2] for row in gate_plan.repair.before if row[0] == author.top_role.id), None)
    moved = [row[2] for row in gate_plan.repair.before if row[0] in gate_plan.repair.moved]
    if top is None or any(position >= top for position in moved):
        notice = "Only the owner or an administrator above both access roles can approve this hierarchy repair."
        return replace(gate_plan, blockers=gate_plan.blockers + (notice,))
    return gate_plan


class ServerSetupCog(commands.Cog):
    def __init__(self, bot, picker=None):
        self.bot = bot
        self.pending = {}
        self.staff_pending = {}
        self.locks = {}
        self.picker = picker if picker is not None else PickerService(bot)

    async def cog_load(self):
        await self.picker.restore()

    async def cog_unload(self):
        self.picker.stop()

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        await self.picker.forget_messages(payload.guild_id, payload.channel_id, {payload.message_id})

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        await self.picker.forget_messages(payload.guild_id, payload.channel_id, payload.message_ids)

    @commands.group(name="setupserver", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def setup_server(self, ctx):
        await ctx.send(
            "Use setupserver preview existing to add missing channels and roles, or "
            "setupserver preview fresh [server name] for a new server, or "
            "setupserver preview managed [server name] for role-based access. "
            "Use managed-clean to additionally archive unused default voice. "
            "New text channels get topics; blank existing topics are filled, custom topics preserved. "
            "Nothing changes until you confirm the preview. Owner-only: setupserver grimmstaff preview. "
            "After successful setup, Curse creates a pinned campaign welcome within about a minute; cleanup preserves it."
        )

    @setup_server.command(name="preview")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def preview(self, ctx, mode: str = "existing", *, name: str | None = None):
        try:
            template = server_layout.read_template()
            plan = server_layout.plan_layout(ctx.guild, template, mode, name)
            missing = server_layout.missing_permissions(ctx.guild, plan)
            picker_plan = await self.picker.plan(ctx.guild, template, mode)
            gate_plan = await arrival_gate.plan(ctx.guild, template, plan, mode)
            gate_plan = check_repair_actor(ctx.guild, ctx.author, gate_plan)
            colour_plan = await setup_role_style.plan(ctx.guild, ctx.author)
            if gate_plan and (gate_plan.steps or (gate_plan.repair and gate_plan.repair.changed)):
                missing = sorted(set(missing) | {flag for flag in ("manage_roles", "manage_channels")
                                                 if not getattr(ctx.guild.me.guild_permissions, flag, False)})
        except (ValueError, OSError, KeyError, PickerError, arrival_gate.GateError, sqlite3.Error, discord.HTTPException) as exc:
            await ctx.send(f"Setup preview failed: {exc}")
            return
        token = secrets.token_hex(4)
        self.pending[ctx.guild.id] = Preview(
            ctx.author.id, token, time.monotonic() + 300, mode, name, template, plan, picker_plan, gate_plan, colour_plan
        )
        lines = [f"**Server setup preview ({mode}):**"]
        lines.extend(f"• {step.display()}" for step in plan)
        if not plan:
            lines.append("No layout changes needed; applying will save the channel mapping.")
        if picker_plan is not None:
            lines.append(picker_plan.display())
        if gate_plan is not None:
            lines.extend(gate_plan.display())
        lines.extend(colour_plan.display())
        lines.append("After successful campaign-channel setup, Curse creates a pinned welcome within about a minute; cleanup preserves it.")
        if mode in server_layout.MANAGED_MODES:
            lines.extend([
                "Managed mode replaces overrides only on listed template channels and moves them as shown.",
                "Staff is a moderation role; assign it only to trusted staff. Normal setup never assigns Staff.",
                "No channels are deleted; unrelated channels and permissions are unchanged except the listed baseline repairs.",
                "Previous channel overrides and role/category positions are backed up locally before applying.",
            ])
        else:
            lines.extend([
                "Existing channels and roles will not be deleted; only the listed access-role positions may change.",
                ("Only listed baseline permission, hierarchy and @everyone/Newcomer/Goons/Goonets overwrite repairs will change."
                 if gate_plan is not None else "Existing channel and role permissions stay unchanged."),
                "New roles get no elevated permissions.",
            ])
        lines.append("Existing custom channel topics are preserved. Voice channel purposes are in related text topics.")
        if missing:
            lines.append("Missing bot permissions: " + ", ".join(missing))
        if gate_plan is not None and gate_plan.blockers:
            self.pending.pop(ctx.guild.id, None)
            lines.append("Nothing will change. Resolve the arrival gate blockers and preview again.")
        else:
            lines.append(f"To apply this exact preview within five minutes: `{ctx.prefix}setupserver apply {token}`")
        await send_lines(ctx, lines)

    @setup_server.command(name="apply")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def apply(self, ctx, token: str):
        lock = self.locks.setdefault(ctx.guild.id, asyncio.Lock())
        async with lock:
            preview = self.pending.get(ctx.guild.id)
            if (
                preview is None or preview.owner_id != ctx.author.id
                or preview.expires < time.monotonic()
                or not secrets.compare_digest(preview.token, token)
            ):
                await ctx.send("No matching preview. Ask for a new preview first.")
                return
            self.pending.pop(ctx.guild.id, None)
            completed = []
            try:
                template = server_layout.read_template()
                current = server_layout.plan_layout(ctx.guild, template, preview.mode, preview.name)
                picker_plan = await self.picker.plan(ctx.guild, template, preview.mode)
                gate_plan = await arrival_gate.plan(ctx.guild, template, current, preview.mode)
                gate_plan = check_repair_actor(ctx.guild, ctx.author, gate_plan)
                colour_plan = await setup_role_style.plan(ctx.guild, ctx.author)
                if (template != preview.template or current != preview.plan or picker_plan != preview.picker_plan
                        or gate_plan != preview.gate_plan or colour_plan != preview.colour_plan):
                    await ctx.send("The server or template changed. Preview again before applying.")
                    return
                missing = server_layout.missing_permissions(ctx.guild, current)
                if gate_plan is not None:
                    if gate_plan.blockers:
                        await send_lines(ctx, gate_plan.display() + ["Nothing changed. Resolve blockers and preview again."])
                        return
                    if gate_plan.steps or (gate_plan.repair and gate_plan.repair.changed):
                        missing = sorted(set(missing) | {flag for flag in ("manage_roles", "manage_channels")
                                                         if not getattr(ctx.guild.me.guild_permissions, flag, False)})
                if missing:
                    await ctx.send("Missing bot permissions: " + ", ".join(missing))
                    return
                repair_changes = (gate_plan is not None and (gate_plan.steps or (gate_plan.repair and gate_plan.repair.changed)))
                log_move = any(step.kind == "campaign-log-position" and step.channel_id for step in current)
                topic_changes = any(step.kind in {"topic", "age-restriction"} for step in current)
                if (preview.mode in server_layout.MANAGED_MODES and current) or repair_changes or colour_plan.changes or log_move or topic_changes:
                    backup = list(current) + (gate_plan.backup_changes() if gate_plan is not None else [])
                    server_layout.backup_access(
                        ctx.guild, backup, role_snapshot=gate_plan.repair.before if gate_plan and gate_plan.repair else None,
                        colour_snapshot=[(step.role_id, step.old) for step in colour_plan.changes]
                    )
                await setup_role_style.apply(ctx.guild, ctx.author, colour_plan, completed)
                if gate_plan is not None:
                    await arrival_gate.apply_repair(ctx.guild, gate_plan.repair, f"Arrival gate approved by {ctx.author.id}",
                                                    completed, ctx.author.id)
                created = await server_layout.apply_layout(
                    ctx.guild, current, f"Server setup approved by {ctx.author.id}", completed
                )
                layout = server_layout.capture_layout(ctx.guild, template, created)
                if gate_plan is not None:
                    layout["arrival_gate"] = await arrival_gate.apply(
                        ctx.guild, gate_plan, layout, f"Arrival gate approved by {ctx.author.id}", completed, ctx.author.id
                    )
                    completed.append("Arrival gate verified: only New Here is readable before Member selection.")
                server_layout.save_state(ctx.guild.id, layout)
            except (discord.HTTPException, ValueError, OSError, KeyError, PickerError, arrival_gate.GateError, sqlite3.Error) as exc:
                await send_lines(ctx, [f"Setup stopped: {exc}", "Completed actions:",
                                       *(completed or ["No changes applied."]), "Preview again to continue."])
                return
            if picker_plan is not None:
                try:
                    completed.append(await self.picker.ensure(ctx.guild, layout))
                except PickerError as exc:
                    completed.append(f"Welcome role menu not configured: {exc} Preview again to continue.")
            await send_lines(ctx, ["Setup complete:", *(completed or ["Everything already exists."])])

    @setup_server.command(name="grimmstaff")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def grimm_staff(self, ctx, action: str = "preview", token: str = ""):
        """Owner-only explicit opt-in; normal setup never grants Staff."""
        if ctx.author.id != ctx.guild.owner_id:
            await ctx.send("Only the server owner can opt Grimm into Staff.")
            return
        async with self.locks.setdefault(ctx.guild.id, asyncio.Lock()):
            try:
                if action == "preview":
                    plan = await setup_role_style.plan_staff(ctx.guild, ctx.author)
                    if plan.already:
                        await ctx.send("Grimm already has Staff; nothing changed.")
                        return
                    code = secrets.token_hex(4)
                    self.staff_pending[ctx.guild.id] = (ctx.author.id, time.monotonic() + 300, code, plan)
                    await ctx.send(
                        f"Opt-in preview: grant configured Staff (ID {plan.staff_id}) only to Grimm (ID {plan.grimm_id}). "
                        "This grants Staff channel access and its configured moderation capabilities. No other role changes. "
                        f"Confirm within five minutes: `{ctx.prefix}setupserver grimmstaff apply {code}`"
                    )
                elif action == "apply":
                    pending = self.staff_pending.get(ctx.guild.id)
                    if (pending is None or pending[0] != ctx.author.id or pending[1] < time.monotonic()
                            or not secrets.compare_digest(pending[2], token)):
                        await ctx.send("No matching Grimm Staff preview; preview again.")
                        return
                    self.staff_pending.pop(ctx.guild.id, None)
                    await ctx.send(await setup_role_style.grant_staff(ctx.guild, ctx.author, pending[3]))
                else:
                    await ctx.send("Use setupserver grimmstaff preview or setupserver grimmstaff apply TOKEN.")
            except (ValueError, KeyError, OSError, discord.HTTPException) as exc:
                await ctx.send(f"Grimm Staff setup stopped: {exc}")


async def setup(bot):
    await bot.add_cog(ServerSetupCog(bot))
