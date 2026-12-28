"""Private, fictional, consent-gated campaign interactions."""
import asyncio
import sqlite3

import discord

from src import server_layout
from src.campaign import CampaignError, quest, active
from src.campaign_consumables import SABOTAGE_ITEMS, consumable_price_lines


def private_context(ctx):
    return (ctx.guild is None and getattr(ctx.channel, "type", None) is discord.ChannelType.private
            and not getattr(ctx.author, "bot", True))


def _eligible(state, user):
    player = state.get("players", {}).get(str(user), {})
    return bool(quest(state) and player.get("active") and not player.get("paused") and player.get("hp", 0) > 0)


class SecretMenu:
    def __init__(self, bot, store):
        self.bot = bot
        self.store = store
        self.choices = {}
        self.selection = {}
        self.victims = {}

    async def _say(self, ctx, message):
        await ctx.send(message[:1900], allowed_mentions=discord.AllowedMentions.none())

    async def _member(self, guild, channel, user):
        try:
            member = await guild.fetch_member(int(user))
        except discord.NotFound:
            return None
        if (member.id != int(user) or member.bot or member.guild.id != guild.id
                or not channel.permissions_for(member).view_channel):
            return None
        return member

    async def _campaigns(self, user):
        layout = server_layout.read_state()
        entries = []
        for guild in sorted(getattr(self.bot, "guilds", ()), key=lambda item: item.id):
            captured = layout.get(str(guild.id), {}).get("channels", {}).get("campaign")
            if captured is None:
                channels = await guild.fetch_channels()
                candidates = [c for c in channels if c.type is discord.ChannelType.text and c.name == "neon-goon-city"]
                if len(candidates) != 1:
                    continue
                channel = candidates[0]
            else:
                channel = await self.bot.fetch_channel(captured)
                if channel.id != captured:
                    continue
            if channel.type is not discord.ChannelType.text or channel.guild.id != guild.id:
                continue
            member = await self._member(guild, channel, user)
            if member is None:
                continue
            state = await asyncio.to_thread(self.store.load, guild.id, channel.id)
            if not state or not quest(state) or not state.get("players", {}).get(str(user), {}).get("active"):
                continue
            entries.append(((guild.id, channel.id, state["campaign_id"]), guild, channel, state))
        return entries

    async def _targets(self, ctx, entries):
        self.choices[ctx.author.id] = tuple(entry[0] for entry in entries)
        lines = ["Choose your active campaign: ?cybersecret select <number>."]
        for i, (_, guild, _, state) in enumerate(entries, 1):
            line = f"{i}. {discord.utils.escape_markdown(guild.name)[:100]} — {quest(state)[0]}"
            if sum(len(row) + 1 for row in lines) + len(line) > 1700:
                await self._say(ctx, "\n".join(lines))
                lines = []
            lines.append(line)
        if lines:
            await self._say(ctx, "\n".join(lines))

    async def _menu(self, ctx, entry):
        key, guild, channel, state = entry
        actor = str(ctx.author.id)
        flags = state.get("private_sabotage", {})
        consent = flags.get("consent", {})
        owned = state["players"][actor]["inventory"]
        items_owned = ", ".join(f"{item}: {owned.get(item, 0)}" for item in SABOTAGE_ITEMS)
        lines = [
            f"Private fictional interactions — {discord.utils.escape_markdown(guild.name)[:100]}",
            "Game-only actions; one attempt per chapter. Both humans must independently opt in. "
            "Opt out any time to cancel an incoming queued effect.",
            "?cybersecret pvp on/off — enable or disable consenting party interactions.",
            f"Your consent: {'on' if consent.get(actor) else 'off'}.",
            "?cybersecret targets — list active campaigns; ?cybersecret select <number> — choose.",
            "?cybersecret buy <item> — purchase privately outside combat.",
            "?cybersecret sabotage glitch_chip <number|npc> — one -2 accuracy effect.",
            "?cybersecret sabotage flame_patch <number|npc> — one nonlethal 2 HP effect.",
            "?cybersecret sabotage glitch_brick party — one harmless delayed group exchange/detour; unanimous consent in groups.",
            "NPC actions use your turn and lock in the current chapter route. "
            "Use ?cyberchoose <route> first if you want a different route. Success weakens the next fictional foe.",
            *consumable_price_lines("sabotage"),
            "Your private items: " + items_owned,
            "Opted-in eligible party targets:",
        ]
        choices = []
        for uid in active(state):
            if uid == actor or not consent.get(uid) or not _eligible(state, uid):
                continue
            member = await self._member(guild, channel, uid)
            if member is None:
                continue
            choices.append(uid)
            lines.append(f"{len(choices)}. {discord.utils.escape_markdown(member.display_name)[:60]}")
        self.victims[ctx.author.id] = (key, state["chapter"], tuple(choices))
        if not choices:
            lines.append("None currently. NPC is available outside combat; no other-player action is allowed without consent.")
        await self._say(ctx, "\n".join(lines))

    async def invoke(self, ctx, operation="status", value=""):
        # Never respond when invoked publicly, including arbitrary server channels.
        if not private_context(ctx):
            return
        actor = ctx.author.id
        operation = operation.casefold()
        value = value.strip().casefold()
        try:
            entries = await self._campaigns(actor)
            by_key = {entry[0]: entry for entry in entries}
            if not entries:
                self.selection.pop(actor, None)
                self.choices.pop(actor, None)
                self.victims.pop(actor, None)
                await self._say(ctx, "No eligible active campaign character found.")
                return
            if operation == "targets":
                await self._targets(ctx, entries)
                return
            if operation == "select":
                choices = self.choices.get(actor, ())
                if not value.isascii() or not value.isdecimal() or len(value) > 5 or not 1 <= int(value) <= len(choices):
                    await self._targets(ctx, entries)
                    return
                selected = choices[int(value) - 1]
                if selected not in by_key:
                    await self._targets(ctx, entries)
                    return
                self.selection[actor] = selected
                await self._menu(ctx, by_key[selected])
                return
            selected = self.selection.get(actor)
            if selected is not None and selected not in by_key:
                self.selection.pop(actor, None)
                self.victims.pop(actor, None)
                await self._say(ctx, "Your selected campaign is no longer eligible. Choose again.")
                await self._targets(ctx, entries)
                return
            if selected is None and len(entries) != 1:
                await self._targets(ctx, entries)
                return
            entry = by_key[selected] if selected is not None else entries[0]
            key, guild, channel, state = entry
            self.selection[actor] = key
            if operation in {"status", "help"}:
                await self._menu(ctx, entry)
                return
            victim = None
            if operation == "pvp":
                action, args = "secretpvp", (value,)
            elif operation == "buy":
                action, args = "secretbuy", (value,)
            elif operation == "sabotage":
                parts = value.split()
                if len(parts) != 2 or parts[0] not in SABOTAGE_ITEMS:
                    await self._menu(ctx, entry)
                    return
                item, target = parts
                if target not in {"npc", "party"}:
                    listed = self.victims.get(actor)
                    if (not listed or listed[:2] != (key, state["chapter"]) or not target.isascii()
                            or not target.isdecimal() or len(target) > 2 or not 1 <= int(target) <= len(listed[2])):
                        await self._menu(ctx, entry)
                        return
                    target = listed[2][int(target) - 1]
                    victim = await self._member(guild, channel, target)
                    if victim is None:
                        await self._say(ctx, "That target is no longer eligible.")
                        return
                action, args = "secretsabotage", (item, target)
                if item == "glitch_brick":
                    for member_id in active(state):
                        if await self._member(guild, channel, member_id) is None:
                            await self._say(ctx, "All party members must still be eligible for a group interaction.")
                            return
            else:
                await self._menu(ctx, entry)
                return
            result, _ = await asyncio.to_thread(
                self.store.apply, key[0], key[1], actor, action, *args, expected_campaign_id=key[2], expected_revision=state["revision"])
            await self._say(ctx, result)
            if victim is not None:
                try:
                    await victim.send("A fictional private game effect is queued for your next attack or skill check. "
                                      "You can cancel it by opting out with ?cybersecret pvp off.",
                                      allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass  # No public fallback or identity leakage.
        except CampaignError as exc:
            await self._say(ctx, str(exc))
        except (discord.HTTPException, discord.InvalidData, OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
            await self._say(ctx, "Could not verify your campaign or save the private action. Check your private menu.")
