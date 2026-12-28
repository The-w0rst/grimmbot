"""Short-lived, owner-bound Discord buttons/selects; never a command router."""
from collections import OrderedDict
import asyncio
import time

import discord


CONTROL_TTL = 90
MAX_VIEWS = 128
RETIRE_TIMEOUT = 5
MAX_RETIRE_EDITS = 8
EXPIRED = "This menu is no longer active. Reopen its typed command to try again."


class ControlRegistry:
    """Only one current menu per guild/channel/member; bound total memory."""

    def __init__(self, limit=MAX_VIEWS):
        self.limit = limit
        self.views = OrderedDict()
        self.edits = set()

    def replace(self, view):
        previous = self.views.pop(view.scope, None)
        if previous:
            previous.retire()
        self.views[view.scope] = view
        while len(self.views) > self.limit:
            _, oldest = self.views.popitem(last=False)
            oldest.retire()

    def discard(self, view):
        if self.views.get(view.scope) is view:
            self.views.pop(view.scope)

    def remove_components(self, message):
        """Best effort, bounded edit of only the message originally sent with this view."""
        if len(self.edits) >= min(self.limit, MAX_RETIRE_EDITS):
            return

        async def edit():
            try:
                await asyncio.wait_for(message.edit(view=None), timeout=RETIRE_TIMEOUT)
            except (discord.HTTPException, OSError, asyncio.TimeoutError):
                pass

        task = asyncio.create_task(edit())
        self.edits.add(task)
        task.add_done_callback(self.edits.discard)

    def close(self):
        for view in list(self.views.values()):
            view.retire()
        self.views.clear()


def context_scope(ctx):
    guild, channel, actor = (getattr(ctx, name, None) for name in ("guild", "channel", "author"))
    if not guild or not channel or not actor or getattr(actor, "bot", False):
        return None
    return guild.id, channel.id, actor.id


class _ChoiceButton(discord.ui.Button):
    def __init__(self, key, label, *, row, style):
        super().__init__(label=label, row=row, style=style)
        self.key = key

    async def callback(self, interaction):
        await self.view.submit(interaction, self.key)


class _ChoiceSelect(discord.ui.Select):
    def __init__(self, options, *, placeholder):
        super().__init__(options=[discord.SelectOption(label=label, value=key) for key, label in options],
                         placeholder=placeholder, min_values=1, max_values=1)

    async def callback(self, interaction):
        await self.view.submit(interaction, self.values[0])


class ScopedControls(discord.ui.View):
    """A view can submit exactly one fixed choice, by the original requesting member."""

    def __init__(self, scope, options, handler, registry, *, select=False, timeout=CONTROL_TTL):
        super().__init__(timeout=timeout)
        self.scope, self.handler, self.registry = scope, handler, registry
        self.expires = time.monotonic() + timeout
        self.used = False
        self.message = None
        self.retired = False
        self.removal_requested = False
        self.options = dict(options)
        if select:
            self.add_item(_ChoiceSelect(options, placeholder="Choose an available scene"))
        else:
            for index, (key, label) in enumerate(options):
                style = discord.ButtonStyle.secondary if key == "inventory" else discord.ButtonStyle.primary
                self.add_item(_ChoiceButton(key, label, row=index // 5, style=style))

    def bind_message(self, message):
        # Never edit an arbitrary interaction message or a fresh menu response.
        # The only source is the Message returned by our own send.
        if self.message is not None or self.removal_requested:
            return
        if not isinstance(getattr(message, "id", None), int) or getattr(getattr(message, "channel", None), "id", None) != self.scope[1]:
            return
        self.message = message
        if self.retired:
            self._remove_components()

    def _remove_components(self):
        if self.message is not None and not self.removal_requested:
            self.removal_requested = True
            message, self.message = self.message, None
            self.registry.remove_components(message)

    def retire(self):
        self.retired = True
        self.registry.discard(self)
        self.stop()
        self._remove_components()

    async def interaction_check(self, interaction):
        guild, channel, user = interaction.guild, interaction.channel, interaction.user
        if ((getattr(guild, "id", None), getattr(channel, "id", None), getattr(user, "id", None)) != self.scope
                or getattr(user, "bot", False)):
            await interaction.response.send_message("Open your own menu in this server.", ephemeral=True)
            return False
        permissions = interaction.permissions
        if not (permissions.view_channel and permissions.send_messages):
            await interaction.response.send_message("You no longer have permission to use this channel.", ephemeral=True)
            return False
        app_permissions = getattr(interaction, "app_permissions", None)
        if app_permissions is not None and not (app_permissions.view_channel and app_permissions.send_messages):
            await interaction.response.send_message("The bot can no longer reply in this channel.", ephemeral=True)
            return False
        if (self.used or self.is_finished() or time.monotonic() >= self.expires
                or self.registry.views.get(self.scope) is not self):
            self.retire()
            await interaction.response.send_message(EXPIRED, ephemeral=True)
            return False
        return True

    async def submit(self, interaction, choice):
        if not await self.interaction_check(interaction):
            return
        if choice not in self.options:
            await interaction.response.send_message(EXPIRED, ephemeral=True)
            return
        # Claim synchronously before the first await, preventing double clicks.
        self.used = True
        self.retire()
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.handler(interaction, choice)

    async def on_timeout(self):
        self.retire()


def make_controls(ctx, options, handler, registry, *, select=False):
    scope = context_scope(ctx)
    if scope is None or not options:
        return None
    view = ScopedControls(scope, options, handler, registry, select=select)
    registry.replace(view)
    return view
