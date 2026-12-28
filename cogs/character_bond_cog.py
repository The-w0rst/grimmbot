"""Opt-in local character relationships; no passive chat listener or AI."""
import asyncio
import logging
import sqlite3
import threading

import discord
from discord.ext import commands
from types import SimpleNamespace

from src.character_bonds import (
    CharacterBonds, PERSONAS, MAX_AFFINITY, DAILY_LIMIT, CREDIT_COOLDOWN, BRANCH_UNLOCK,
    SQUAD_FAMILY_AFFINITY, interaction_category,
)
from src.character_social import BRANCHES, SCENES, get_branch, get_scene
from src.custom_emoji import send_character, character_line
from src.persona_responses import ResponsePool
from src.scoped_controls import ControlRegistry, make_controls

logger = logging.getLogger(__name__)
PREFIXES = {"grimm": "!", "bloom": "*", "curse": "?"}
CATEGORY_NAMES = {"banter": "Banter", "care": "Support", "play": "Play", "conversation": "Conversations"}
STORAGE_ERROR = "Local character progress is unavailable right now. Please try again later."

# Scripted callbacks only. No inference from message text, identifiers, or private data.
GREETINGS = {
    "grimm": (
        ("Another soul at the crypt. You can stay.", "Name's Grimm. Try not to trip over the bones."),
        ("You're becoming a familiar face around here.", "Ah, our paths cross again. The crypt remembers."),
        ("You're a solid squadmate. That's a rare compliment.", "You've earned some respect in the crypt."),
        ("The vault is open to a seasoned squadmate. Don't make it weird.", "You've put in the time. The skull council approves."),
    ),
    "bloom": (
        ("Hi! Welcome to the garden of tiny adventures!", "New squad buddy! Let's make something fun today."),
        ("Hey, familiar face! It's lovely seeing you again.", "Look who stopped by the flower patch!"),
        ("You're a wonderful squadmate. High five!", "Your little blossom is growing into a squad legend."),
        ("A garden veteran! Let's celebrate all those little adventures.", "Look at that blooming squad record. Nicely done!"),
    ),
    "curse": (
        ("A new visitor. State your sushi intentions.", "You again? Wait, technically you're new."),
        ("I recognize that particular brand of chaos.", "Oh, it's the regular from the tuna counter."),
        ("You've earned honorary cat-squad privileges. Strictly imaginary ones.", "The council of cats begrudgingly approves."),
        ("A veteran of this nonsense. Impressive endurance.", "You're officially elite at surviving feline commentary."),
    ),
}

MEMORY_LINES = {
    "grimm": {
        "banter": ("Gloomy banter leads your profile. A respectable choice.", "The gloomy lines are your top credited category."),
        "care": ("The squad's protective side leads your profile. Good judgment.", "Support leads your profile. The squad's got each other's backs."),
        "play": ("The spooky antics lead your profile. The bones approve.", "More crypt theatrics? The scythe could use some exercise."),
        "conversation": ("Conversation leads your profile.", "Quiet talks are a nice change from the usual chaos."),
    },
    "bloom": {
        "banter": ("Silly banter is your top credited category!", "Bubbly chatter is leading your profile!"),
        "care": ("Kindness is your leading garden activity!", "The warm-and-fuzzy category is leading your profile!"),
        "play": ("Little games and sparkles lead your profile!", "Play is your leading garden activity. Let's keep it fun!"),
        "conversation": ("Conversation is leading your profile!", "These little conversation moments are lovely."),
    },
    "curse": {
        "banter": ("Sass is your leading profile category. Interesting.", "Cat commentary leads your credited categories."),
        "care": ("A suspiciously wholesome record. How unusual.", "Kindness? Fine. The cat council will consider it."),
        "play": ("Tiny chaos routines lead your record. Fair.", "Paw theatrics lead your profile."),
        "conversation": ("Conversation leads your record. Counted as points, not words.",
                         "Conversation is your top category. Fine. Sushi first, conversation second."),
    },
}


def _tier_index(affinity):
    if affinity >= 35:
        return 3
    if affinity >= 15:
        return 2
    if affinity >= 5:
        return 1
    return 0


class CharacterBondCog(commands.Cog):
    """Local and explicit player-character progression, per server and per persona."""

    def __init__(self, bot, store=None):
        self.bot = bot
        self.persona = getattr(bot, "squad_persona", "")
        self._store = store
        self.controls = ControlRegistry()
        self._store_lock = threading.Lock()
        # Shared script shuffle bags retain no Discord member identifiers.
        self.responses = ResponsePool(max_pools=32)

    @property
    def store(self):
        if self._store is None:
            with self._store_lock:
                if self._store is None:
                    self._store = CharacterBonds()
        return self._store

    async def _call_store(self, operation, *args, **kwargs):
        """Resolve even the lazy database constructor inside a worker thread."""
        def run():
            return getattr(self.store, operation)(*args, **kwargs)

        return await asyncio.to_thread(run)

    @property
    def prefix(self):
        return PREFIXES.get(self.persona, "!")

    def _identity(self, ctx):
        guild, author = getattr(ctx, "guild", None), getattr(ctx, "author", None)
        if self.persona not in PERSONAS or guild is None or author is None or getattr(author, "bot", False):
            return None
        return guild.id, author.id, self.persona

    async def _say(self, ctx, line, *, view=None):
        if view:
            message = await ctx.send(character_line(ctx.guild, self.persona, line), view=view,
                                     allowed_mentions=discord.AllowedMentions.none())
            view.bind_message(message)
        else:
            await send_character(ctx, self.persona, line)

    def cog_unload(self):
        self.controls.close()

    def _scene_controls(self, ctx, profile, scene=None):
        expected = profile.menu_epoch, profile.menu_revision
        if scene:
            options = [("a", "Choose A"), ("b", "Choose B")]
        else:
            options = [(item.slug, item.title) for item in SCENES[self.persona] if profile.affinity >= item.minimum]

        async def handle(interaction, choice):
            await self._scene_choice(interaction, choice, expected, scene.slug if scene else None)

        return make_controls(ctx, options, handle, self.controls, select=scene is None)

    async def _scene_choice(self, interaction, choice, expected, scene_id):
        async def reply(text):
            await interaction.followup.send(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

        identity = interaction.guild.id, interaction.user.id, self.persona
        if self.persona not in PERSONAS:
            await reply("This character is unavailable.")
            return
        if scene_id is None:
            # Browsing has no side effects. Verify the profile before offering a choice.
            try:
                profile = await self._call_store("get", *identity)
            except (sqlite3.Error, OSError):
                await reply(STORAGE_ERROR)
                return
            if not profile or (profile.menu_epoch, profile.menu_revision) != expected:
                await reply(f"Your bond changed. Reopen {self.prefix}bond scene.")
                return
            scene = get_scene(self.persona, choice)
            if scene is None or profile.affinity < scene.minimum:
                await reply(f"Scene unavailable. Reopen {self.prefix}bond scene.")
                return
            ctx = SimpleNamespace(guild=interaction.guild, channel=interaction.channel,
                                  author=interaction.user, send=interaction.channel.send)
            await self._scene_preview(ctx, profile, scene)
            await reply("Scene opened in this channel.")
            return
        scene = get_scene(self.persona, scene_id)
        if scene is None or choice not in {"a", "b"}:
            await reply(f"Scene unavailable. Reopen {self.prefix}bond scene.")
            return
        try:
            result = await self._call_store("scene", *identity, scene.slug, choice, expected=expected)
        except (sqlite3.Error, OSError):
            await reply(STORAGE_ERROR)
            return
        if result.status != "ok":
            await reply(self._scene_failure(result))
            return
        # Same authored result as a typed A/B choice. No private progress raw data.
        ctx = SimpleNamespace(guild=interaction.guild, channel=interaction.channel,
                              author=interaction.user, send=interaction.channel.send)
        await self._say(ctx, self._scene_outcome(scene, choice, result))
        await reply("Scene saved. See the channel for the outcome.")

    async def _scene_preview(self, ctx, profile, scene):
        await self._say(ctx, f"**{scene.title}**\n{scene.prompt}\n"
                        f"A — {scene.choices[0]}: `{self.prefix}bond scene {scene.slug} a`\n"
                        f"B — {scene.choices[1]}: `{self.prefix}bond scene {scene.slug} b`\n"
                        "Choose either for a different scripted outcome. No real items, money, roles or campaign turns at risk.",
                        view=self._scene_controls(ctx, profile, scene))

    def _scene_failure(self, result):
        if result.status == "cooldown":
            return f"Try another bond scene or talk in {result.wait_seconds} second(s). No progress was lost."
        return f"Scene unavailable. Reopen `{self.prefix}bond scene` to check your progress."

    def _scene_outcome(self, scene, selected, result):
        outcome = scene.outcomes[0 if selected == "a" else 1]
        if result.new_keepsake:
            outcome += f"\nNew cosmetic keepsake: **{scene.keepsake}**."
        if result.credited:
            outcome += f" (+1 affinity: {result.profile.affinity}/{MAX_AFFINITY})"
        else:
            outcome += " (No additional affinity this time; your normal reward limits still apply.)"
        return outcome + f"\n`{self.prefix}bond scene` · `{self.prefix}bond tree`"

    def _intro(self):
        return (
            f"**{self.persona.title()} bond** (optional local game progress)\n"
            f"`{self.prefix}bond join` — explicitly enable this character's progress in this server.\n"
            f"`{self.prefix}bond talk` — a short scripted conversation.\n"
            f"`{self.prefix}bond status` / `{self.prefix}bond achievements` — your own progress.\n"
            f"`{self.prefix}bond tree` — view character branches, unlocks and badges.\n"
            f"`{self.prefix}bond branch` — choose or change your preferred relationship path.\n"
            f"`{self.prefix}bond scene` — play a short social scene with two choices (menu or typed commands).\n"
            f"`{self.prefix}bond keepsakes` / `{self.prefix}bond squad` — your scene trophies and squad bonds.\n"
            f"`{self.prefix}bond leave` — opt out and delete this character's progress in this server.\n"
            f"`{self.prefix}bond privacy` — what is stored. "
            "Replies are visible in the channel where you run these commands."
        )

    def _privacy(self):
        return (
            "Bond is disabled until you join, separately for each character and server. "
            "It saves only server/member/character IDs, affinity and category counts, "
            "UTC daily reward count, last credit/conversation times, your optional fixed branch ID, "
            "scene-completion flags and menu generation/revision. No raw messages, "
            "command arguments, passive chat monitoring, external API, unsolicited messages, or public leaderboard. "
            f"Only specified direct personality commands, bond talks and scripted scenes can earn one point every {CREDIT_COOLDOWN // 60} minutes, "
            f"up to {DAILY_LIMIT} points per UTC day and {MAX_AFFINITY} total. Scene keepsakes are cosmetic, unique and do not change roles. "
            f"Use `{self.prefix}bond leave` to delete your saved profile for this character/server. "
            "Profiles are also removed when Discord reports that you or this bot left the server."
        )

    async def _failed(self, ctx):
        logger.warning("Character bond store unavailable; no message text retained.")
        await ctx.send(STORAGE_ERROR)

    @commands.group(name="bond", invoke_without_command=True)
    @commands.guild_only()
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def bond(self, ctx):
        """Show the opt-in, API-free character relationship commands."""
        if self._identity(ctx) is not None:
            await self._say(ctx, self._intro())

    @bond.command(name="privacy")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def privacy(self, ctx):
        """Explain precisely what relationship progress stores."""
        if self._identity(ctx) is not None:
            await ctx.send(self._privacy())

    @bond.command(name="join")
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def join(self, ctx):
        """Explicitly opt in for this character in this server."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            created = await self._call_store("join", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if created:
            await self._say(ctx, f"You're opted in with {self.persona.title()}! Progress starts at zero.\n{self._privacy()}")
        else:
            await self._say(ctx, "You're already opted in here. Your progress is unchanged.")

    @bond.command(name="leave")
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def leave(self, ctx):
        """Opt out and delete your own profile for this character and server."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            removed = await self._call_store("leave", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        await ctx.send("Opted out. Your saved character progress for this server was deleted." if removed
                       else "You weren't opted in here. No saved profile exists.")

    @bond.command(name="status")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def status(self, ctx):
        """Show only your own affinity and credited activity categories."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            profile = await self._call_store("get", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if profile is None:
            await ctx.send(f"Not opted in. Use `{self.prefix}bond join` if you'd like to start.")
            return
        categories = " · ".join(f"{CATEGORY_NAMES[key]}: {value}" for key, value in profile.counters.items())
        preferred = get_branch(self.persona, profile.branch)
        await self._say(ctx, f"**{self.persona.title()} bond: {profile.tier}** — {profile.affinity}/{MAX_AFFINITY} affinity\n"
                        f"Character title: {profile.character_title} | Path: {preferred.title if preferred else 'Unchosen'}\n"
                        f"{categories}\nKeepsakes: {len(profile.keepsakes)}/{len(SCENES[self.persona])} · `{self.prefix}bond tree`")

    @bond.command(name="achievements", aliases=["badges"])
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def achievements(self, ctx):
        """Show your own earned character badges."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            profile = await self._call_store("get", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if profile is None:
            await ctx.send(f"Not opted in. Use `{self.prefix}bond join` if you'd like to start.")
            return
        badges = ", ".join(profile.achievements) or "No badges earned yet."
        await self._say(ctx, f"**{self.persona.title()} achievements:** {badges}")

    @bond.command(name="talk")
    @commands.cooldown(1, 5, commands.BucketType.member)
    async def talk(self, ctx):
        """Enjoy a personalized scripted reply; durable one-minute cooldown."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            result = await self._call_store("talk", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if result.status == "not_joined":
            await ctx.send(f"Not opted in. Use `{self.prefix}bond join` to enable local character progress.")
            return
        if result.status == "cooldown":
            await ctx.send(f"Try another bond talk in {result.wait_seconds} second(s). No progress was lost.")
            return
        profile = result.profile
        tier = _tier_index(profile.affinity)
        line = self.responses.choose((self.persona, tier), GREETINGS[self.persona][tier])
        favorite = profile.favorite
        if favorite is not None:
            # The category is a fixed counter label, not the member's message.
            line += " " + self.responses.choose((self.persona, favorite), MEMORY_LINES[self.persona][favorite])
        if preferred := get_branch(self.persona, profile.branch):
            index = min(2, int(profile.affinity >= 35) + int(profile.affinity >= 70))
            line += " " + preferred.dialogue[index]
        if result.credited:
            line += f" (+1 affinity: {profile.affinity}/{MAX_AFFINITY})"
        await self._say(ctx, line)

    async def _social_profile(self, ctx, identity):
        """Display only the caller's profile and refuse implicit enrollment."""
        try:
            profile = await self._call_store("get", *identity)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return None
        if profile is None:
            await ctx.send(f"Not opted in. Use `{self.prefix}bond join` if you'd like to start.")
        return profile

    @bond.command(name="tree")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def tree(self, ctx):
        """View three relationship paths, earned branch badges and scene unlocks."""
        identity = self._identity(ctx)
        if identity is None:
            return
        profile = await self._social_profile(ctx, identity)
        if profile is None:
            return
        lines = [f"**{self.persona.title()} relationship tree — {profile.character_title}** ({profile.affinity}/100)",
                 f"Pick a preferred branch at {BRANCH_UNLOCK} affinity; play any unlocked scene, even before choosing.",
                 f"Choose or change: `{self.prefix}bond branch <path>` · Switch without losing milestones."]
        for branch in BRANCHES[self.persona]:
            active = " (preferred)" if branch.slug == profile.branch else ""
            lines.append(f"**{branch.title}{active}** — {branch.description} [`{branch.slug}`]")
            for index, (minimum, badge) in enumerate(zip((15, 35, 70), branch.badges), 1):
                mark = "✓" if badge in profile.branch_badges[branch.slug] else "○"
                lines.append(f"{mark} {badge}: {minimum} affinity + {index} path scene(s)")
        lines.append(f"Try `{self.prefix}bond scene` to see paths' available scenes. At 100: unique title; no real role changes.")
        await self._say(ctx, "\n".join(lines))

    @bond.command(name="branch")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def branch(self, ctx, path: str = ""):
        """Choose a preferred story branch at 15 affinity, or use clear to unset it."""
        identity = self._identity(ctx)
        if identity is None:
            return
        profile = await self._social_profile(ctx, identity)
        if profile is None:
            return
        paths = " / ".join(f"`{self.prefix}bond branch {branch.slug}`" for branch in BRANCHES[self.persona])
        if not path:
            preferred = get_branch(self.persona, profile.branch)
            await self._say(ctx, f"Preferred path: **{preferred.title if preferred else 'Unchosen'}**. "
                            f"At {BRANCH_UNLOCK} affinity choose: {paths}. "
                            f"`{self.prefix}bond branch clear` unsets the preference. "
                            "All earned badges and keepsakes remain; every branch's scenes stay playable.")
            return
        path = path.casefold()
        try:
            result = await self._call_store("choose_branch", *identity, None if path == "clear" else path)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if result == "locked":
            await ctx.send(f"Choose a preferred path at {BRANCH_UNLOCK} affinity. Scenes still earn points before then.")
        elif result == "not_joined":
            await ctx.send(f"Not opted in. Use `{self.prefix}bond join`.")
        elif result == "invalid":
            await ctx.send(f"Unknown path. Choose {paths}.")
        elif result == "unchanged":
            await ctx.send("Your preferred path is already set that way.")
        else:
            title = get_branch(self.persona, path).title if path != "clear" else "Unchosen"
            await self._say(ctx, f"Preferred path: **{title}**. Your affinity, badges and keepsakes are unchanged.")

    @bond.command(name="scene", aliases=["activity"])
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def scene(self, ctx, scene_id: str = "", choice: str = ""):
        """Browse short offline social scenes or choose A/B; no campaign or real-world effect."""
        identity = self._identity(ctx)
        if identity is None:
            return
        profile = await self._social_profile(ctx, identity)
        if profile is None:
            return
        if not scene_id:
            lines = [f"**{self.persona.title()}'s social scenes** (outside campaign, no AI)"]
            for branch in BRANCHES[self.persona]:
                lines.append(f"**{branch.title}**")
                for scene in (item for item in SCENES[self.persona] if item.branch == branch.slug):
                    mark = "✓" if scene.slug in profile.completed_scenes else "○"
                    condition = "available" if profile.affinity >= scene.minimum else f"unlocks at {scene.minimum} affinity"
                    lines.append(f"{mark} {scene.title} — {condition} · `{self.prefix}bond scene {scene.slug}`")
            lines.append("Select an available scene or type its command to see A/B options. "
                         "One scene or talk per minute; first completion earns a unique keepsake.")
            await self._say(ctx, "\n".join(lines), view=self._scene_controls(ctx, profile))
            return
        scene = get_scene(self.persona, scene_id.casefold())
        if scene is None:
            await ctx.send(f"Unknown scene. See `{self.prefix}bond scene` for the available list.")
            return
        if profile.affinity < scene.minimum:
            await ctx.send(f"That scene unlocks at {scene.minimum} affinity. Try another from `{self.prefix}bond scene`.")
            return
        if choice.casefold() not in ("a", "b"):
            await self._scene_preview(ctx, profile, scene)
            return
        selected = choice.casefold()
        try:
            result = await self._call_store("scene", *identity, scene.slug, selected)
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        if result.status != "ok":
            await ctx.send(self._scene_failure(result))
        else:
            await self._say(ctx, self._scene_outcome(scene, selected, result))

    @bond.command(name="keepsakes")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def keepsakes(self, ctx):
        """List the caller's unique cosmetic scene trophies and branch achievements."""
        identity = self._identity(ctx)
        if identity is None:
            return
        profile = await self._social_profile(ctx, identity)
        if profile is None:
            return
        items = ", ".join(profile.keepsakes) or "No keepsakes earned yet."
        await self._say(ctx, f"**{self.persona.title()}'s keepsakes ({len(profile.keepsakes)}/{len(SCENES[self.persona])})**\n"
                        f"{items}\nEarn these unique cosmetic trophies through `{self.prefix}bond scene`. "
                        "They are separate from the tradable gift collection and campaign inventory.")

    @bond.command(name="squad")
    @commands.cooldown(1, 3, commands.BucketType.member)
    async def squad(self, ctx):
        """Show the caller's three character affinities and optional Squad Family badge."""
        identity = self._identity(ctx)
        if identity is None:
            return
        try:
            scores = await self._call_store("squad_scores", identity[0], identity[1])
        except (sqlite3.Error, OSError):
            await self._failed(ctx)
            return
        lines = ["**Your squad bonds**"]
        for persona in PERSONAS:
            score = f"{scores[persona]}/{MAX_AFFINITY}" if persona in scores else "not opted in"
            lines.append(f"{persona.title()}: {score}")
        if all(scores.get(persona, -1) >= SQUAD_FAMILY_AFFINITY for persona in PERSONAS):
            lines.append("**Squad Family** — Grimm makes room in the crypt, Bloom prepares three cups, "
                         "and Curse pretends the fourth plate of sushi was a coincidence.")
        else:
            lines.append(f"Unlock the cosmetic Squad Family title by reaching {SQUAD_FAMILY_AFFINITY} affinity with each character.")
        lines.append("Grimm protects Bloom, Bloom brings out Curse's softer side, and Grimm and Curse are reluctant rivals. "
                     "No rivalry reduces your progress with another character.")
        await self._say(ctx, "\n".join(lines))

    @commands.Cog.listener()
    async def on_command_completion(self, ctx):
        """Count successful allowlisted commands, silently and only after opt-in."""
        identity = self._identity(ctx)
        if identity is None:
            return
        command = getattr(ctx, "command", None)
        category = interaction_category(self.persona, getattr(command, "qualified_name", ""))
        if category is None:
            return
        try:
            await self._call_store("credit", *identity, category)
        except (sqlite3.Error, OSError):
            logger.warning("Character bond credit skipped; local storage unavailable.")

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Delete existing profile when Discord reports a real server departure."""
        if self.persona in PERSONAS and not member.bot:
            try:
                await self._call_store("leave", member.guild.id, member.id, self.persona)
            except (sqlite3.Error, OSError):
                logger.warning("Could not remove departed member's local bond profile.")

    @commands.Cog.listener()
    async def on_guild_remove(self, guild):
        """Delete this character's local profiles when it is removed from a server."""
        if self.persona in PERSONAS:
            try:
                await self._call_store("leave_guild", guild.id, self.persona)
            except (sqlite3.Error, OSError):
                logger.warning("Could not remove departed server's local bond profiles.")


async def setup(bot):
    await bot.add_cog(CharacterBondCog(bot))
