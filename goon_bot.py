# Project repository: https://github.com/The-w0rst/grimmbot
import os
import logging
import discord
from discord.ext import commands
from pathlib import Path
import datetime
from config.settings import load_config
from src.logger import setup_logging, log_message
from src.error_handler import setup_error_handlers
from src.supervisor import Supervisor
from src.command_help import send_catalog, send_all
from src.command_routing import GOON_COGS, owner_for, admin_context, private_logs

setup_logging("goon_bot.log")
logger = logging.getLogger(__name__)

supervisor = Supervisor()

# Load a single shared configuration file for all bots
ENV_PATH = Path(__file__).resolve().parent / "config" / "setup.env"
if not ENV_PATH.exists():
    raise SystemExit("config/setup.env missing. Run 'python install.py' first.")
load_config({"DISCORD_TOKEN"})
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID") or 0) or None


def check_required() -> None:
    if not DISCORD_TOKEN:
        logger.error("DISCORD_TOKEN missing")
        raise SystemExit(1)


# Allow '!', '*', and '?' prefixes like the individual bots


async def get_prefix(bot, message):
    prefixes = ["!", "*", "?", "~"]
    return commands.when_mentioned_or(*prefixes)(bot, message)


intents = discord.Intents.default()
intents.message_content = True
intents.members = os.getenv("GOON_MEMBERS_INTENT", "false").lower() == "true"
bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None, allowed_mentions=discord.AllowedMentions.none())
bot.is_squad_supervisor = True
bot.supervisor = supervisor
setup_error_handlers(bot, ADMIN_USER_ID)
START_TIME = datetime.datetime.utcnow()
boot_announced = set()


@bot.check
async def admin_only(ctx):
    return admin_context(ctx)


@bot.event
async def on_ready():
    check_required()
    guilds = ", ".join(g.name for g in bot.guilds)
    cogs = ", ".join(bot.cogs.keys())
    env = {"DISCORD_TOKEN": "configured" if DISCORD_TOKEN else "missing"}
    logger.info("Goon online | guilds: %s | cogs: %s | env: %s", guilds, cogs, env)
    log_message("Goon bot ready")
    for guild in bot.guilds:
        channel = private_logs(guild)
        if channel and guild.id not in boot_announced:
            boot_announced.add(guild.id)
            try:
                await channel.send("Goon control hub online. Admin commands are isolated to this channel; use ~help or ~help-admin.")
            except discord.HTTPException:
                logger.warning("Could not post private startup status.")


@bot.event
async def on_command_error(ctx, error):
    if not admin_context(ctx) or isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, (commands.BotMissingPermissions, commands.MissingPermissions)):
        subject = "I am" if isinstance(error, commands.BotMissingPermissions) else "You are"
        await ctx.send(f"{subject} missing permissions: {', '.join(error.missing_permissions)}. "
                       "Run !permissions to see enabled features.")
        return
    logger.exception("Command error: %s", error)
    await ctx.send("Command failed. Check logs.")


@bot.command(name="help", aliases=["menu"])
async def help_command(ctx):
    """Show Goon's private status and diagnostic commands."""
    await send_catalog(ctx, "goon")


@bot.command(name="help-admin")
@commands.has_guild_permissions(administrator=True)
async def admin_help_command(ctx):
    """Show Goon's private administrative controls."""
    await send_catalog(ctx, "goon", admin=True)


@bot.command(name="helpall")
async def help_all(ctx):
    """Show squad member commands and Goon's private diagnostics."""
    await send_all(ctx)


@bot.command(name="health")
async def health(ctx):
    """Report bot health statistics."""
    try:
        uptime = datetime.datetime.utcnow() - START_TIME
        latency = round(bot.latency * 1000)
        msg = (
            f"Uptime: {uptime}\n"
            f"Ping: {latency} ms\n"
            f"Cogs: {len(bot.cogs)} loaded\n"
            f"{supervisor.report()}"
        )
        await ctx.send(msg)
    except Exception as exc:
        logger.exception("health command failed: %s", exc)


@bot.event
async def on_message(message):
    if message.author.bot:
        return
    ctx = await bot.get_context(message)
    if ctx.valid and owner_for(ctx.prefix, ctx.invoked_with) == "goon" and admin_context(ctx):
        await bot.invoke(ctx)


async def load_startup_cogs():
    for name in GOON_COGS:
        ext = f"cogs.{name}"
        try:
            await bot.load_extension(ext)
            logger.info("Loaded %s", ext)
        except Exception as e:
            logger.warning("Failed to load %s: %s", ext, e)
    bot.loop.create_task(supervisor.watch())


if __name__ == "__main__":
    check_required()
    bot.setup_hook = load_startup_cogs
    supervisor.start()
    try:
        bot.run(DISCORD_TOKEN)
    finally:
        supervisor.stop()
        log_message("Goon shutting down")
