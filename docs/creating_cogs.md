# Creating new cogs

Extend the squad with a normal `discord.py` extension. Keep each public
character separate from Goon's private administration.

1. Create `cogs/my_cog.py`, for example:

```python
from discord.ext import commands

COG_VERSION = "1.0"


class MyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def hello(self, ctx):
        await ctx.send("Hello world!")


async def setup(bot):
    await bot.add_cog(MyCog(bot))
```

2. Add the extension's bare module name to the intended persona in
   `PERSONA_COGS` in `src/command_routing.py`. Add a private administrator
   extension to `GOON_COGS` only if it belongs in Bot Logs. Goon does not
   automatically load files merely because they end in `_cog.py`.
3. Review scopes, cooldowns, permissions and persistence. Do not publish
   tokens, private server data, or user-provided personal content.
4. Update the relevant guide and regenerate the offline command reference:

```bash
python tools/generate_command_reference.py
python tools/generate_command_reference.py --check
python -m pytest
```

The startup tests load all four profiles with fake credentials and blocked
network access. The prefix comes from the owning bot. Owner-only Goon cog
management belongs in private Bot Logs: `~listcogs`, `~reload moderation_cog`,
`~load <allowed-cog>` and `~unload <cog>` accept allowed bare or full names.
They never bypass the allowlist; deploy a reviewed routing change through
GitHub and restart for newly added persona extensions.

### Logging

Use `from src.logger import log_message` for non-sensitive diagnostic
messages. Do not log credentials, private DMs, or raw user input.
