"""Report observed bot status rather than a hard-coded health score."""


def get_menu(bot=None, guild=None):
    if bot is None:
        return "Bot status unavailable."
    supervisor = getattr(bot, "supervisor", None)
    if supervisor is not None:
        return "**Squad process status** (running does not guarantee a Discord connection)\n" + supervisor.report()
    if not getattr(bot, "is_ready", lambda: False)():
        return "Bot is not ready. Use Goon's `~health` in Bot Logs for squad process status."
    name = getattr(getattr(bot, "user", None), "display_name", "This bot")
    latency = round(bot.latency * 1000)
    return f"**{name}: connected** | Ping: {latency} ms. Use `~health` in Bot Logs for the full squad."
