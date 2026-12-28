from src.gift_schedule import eligible_role_effect_members, gift_badge, gift_preview, run_gifts
from src.command_routing import public_chatter_allowed, claim_passive
import discord
from src.role_safety import safe_fun_role
from src.persona_responses import ResponsePool
from src.nickname_effects import NicknameEffects, GRIMM_NICKNAMES
from src.permissions import apply_cooldown, permission_check
from src.custom_emoji import gift_emoji, character_line, send_character
from discord.ext import commands, tasks
import random
import os
from config.settings import get_env_vars

import socketio
from src.logger import log_message

COG_VERSION = "1.5"

# Environment values are read from the parent process
DISCORD_TOKEN = os.getenv("GRIMM_DISCORD_TOKEN")
GRIMM_OPENAI_KEY = tuple(
    get_env_vars(
        "GRIMM_API_KEY_1",
        "GRIMM_API_KEY_2",
        "GRIMM_API_KEY_3",
    )
)
SOCKET_SERVER = os.getenv("SOCKET_SERVER_URL", "").strip()

sio = socketio.Client()
if SOCKET_SERVER:
    try:
        sio.connect(SOCKET_SERVER)
    except Exception as e:
        log_message(f"Failed to connect to Socket.IO dashboard: {type(e).__name__}")


def send_status(status, message):
    if not SOCKET_SERVER or not sio.connected:
        return
    try:
        sio.emit("bot_status", {"bot": "Grimm", "status": status, "message": message})
    except Exception as e:
        log_message(f"SocketIO error: {type(e).__name__}")


class GrimmCog(commands.Cog):
    """GrimmBot personality packaged as a Cog. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.responses = ResponsePool()
        self.nicknames = NicknameEffects()
        self.user_interactions = {}
        self.gifts = [
            {"name": "a polished bone charm", "positive": True},
            {"name": "a dusty old cloak", "positive": False},
            {"name": "a jar of graveyard soil", "positive": False},
            {"name": "a sharpened mini scythe", "positive": True},
            {"name": "a gloom-infused candle", "positive": False},
            {"name": "a protective talisman", "positive": True},
            {"name": "a cracked skull mug", "positive": True},
            {"name": "a batch of burnt cookies from Bloom", "positive": False},
            {"name": "a heavy tome of doom", "positive": False},
            {"name": "a friendly pat on the back", "positive": True},
            {"name": "a vial of shadow essence", "positive": False},
            {"name": "a weathered grave map", "positive": False},
            {"name": "a chilled bottle of ectoplasm", "positive": True},
            {"name": "a shard of night crystal", "positive": False},
            {"name": "a carved bone whistle", "positive": True},
            {"name": "a jar of fake cobwebs", "positive": False},
            {"name": "a rusted lock and key", "positive": False},
            {"name": "a midnight raven feather", "positive": True},
            {"name": "a set of polished teeth", "positive": False},
            {"name": "a cursed coin", "positive": False},
            {"name": "a skeletal hand bookmark", "positive": True},
            {"name": "a gloomcore mixtape", "positive": True},
            {"name": "a wilted black rose", "positive": False},
            {"name": "a phantasmal charm bracelet", "positive": True},
            {"name": "a spider silk pouch", "positive": False},
            {"name": "a pair of cracked goggles", "positive": False},
            {"name": "a cryptic warning note", "positive": False},
            {"name": "a gloom-themed sticker pack", "positive": True},
            {"name": "a chipped obsidian ring", "positive": True},
            {"name": "a haunted mirror fragment", "positive": False},
            {"name": "a pocket-sized skull", "positive": True},
            {"name": "a dusty rattle", "positive": False},
            {"name": "a frayed reaper cloak scrap", "positive": False},
            {"name": "a bone-carved dice set", "positive": True},
            {"name": "a gloom-forged brooch", "positive": True},
            {"name": "a jar of spectral fog", "positive": False},
            {"name": "a tattered wanted poster", "positive": False},
            {"name": "a protective rune stone", "positive": True},
            {"name": "a pair of ominous candles", "positive": False},
            {"name": "a small coffin-shaped box", "positive": True},
            {"name": "a reaper emblem patch", "positive": True},
            {"name": "a cracked hourglass", "positive": False},
            {"name": "a ghostly lullaby sheet", "positive": True},
            {"name": "a gloom-infused quill", "positive": True},
            {"name": "a bottle of midnight oil", "positive": False},
            {"name": "a faintly glowing skull ring", "positive": True},
            {"name": "a pack of doom-themed cards", "positive": True},
            {"name": "a haunting melody box", "positive": True},
            {"name": "a rusty chain link", "positive": False},
            {"name": "a gloom-ward amulet", "positive": True},
        ]
        self.positive_gift_responses = [
            "Grimm grumbles but offers {gift}.",
            "With a hint of kindness, Grimm hands you {gift}.",
            "Grimm nods solemnly and gives you {gift}.",
        ]
        self.negative_gift_responses = [
            "Grimm tosses {gift} at your feet with disdain.",
            "Without much care, Grimm drops {gift} near you.",
            "Grimm sighs heavily and gifts you {gift}.",
        ]
        self.daily_gift.start()

    async def cog_unload(self):
        self.daily_gift.cancel()
        if SOCKET_SERVER:
            try:
                sio.shutdown()
            except Exception as exc:
                log_message(f"Could not close Socket.IO dashboard: {type(exc).__name__}")

    @tasks.loop(minutes=1)
    async def daily_gift(self):
        """Poll every minute for a durable, once-per-24-hour guild gift."""
        await run_gifts(self.bot, "grimm", self._deliver_gift, select=self._select_gift)

    def _select_gift(self, guild, recipient):
        interactions = self.user_interactions.get((guild.id, recipient.id), 0)
        choices = [g for g in self.gifts if g["positive"] == (interactions >= 5)]
        return random.choice(choices)

    async def _deliver_gift(self, guild, channel, recipient, gift=None):
        gift = gift if gift is not None else self._select_gift(guild, recipient)
        if gift["positive"]:
            line = random.choice(self.positive_gift_responses)
            await self.apply_positive_effect(recipient)
        else:
            line = random.choice(self.negative_gift_responses)
            await self.apply_negative_effect(recipient)
        await channel.send(
            f"{gift_emoji(guild, 'grimm')} {recipient.display_name}, " + line.format(gift=gift["name"]) + gift_badge(gift),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def giftpreview(self, ctx):
        """Preview a scheduled gift without changing the schedule or roles."""
        await gift_preview(ctx, "grimm", self.gifts)

    async def apply_positive_effect(self, member: discord.Member):
        guild = member.guild
        if member not in eligible_role_effect_members(guild):
            return
        role = discord.utils.get(guild.roles, name="Grimm's Shield")
        if role is None and guild.me.guild_permissions.manage_roles:
            role = await guild.create_role(
                name="Grimm's Shield", colour=discord.Colour.dark_gray()
            )
        if not safe_fun_role(guild, role):
            return
        try:
            await member.add_roles(role)
        except discord.Forbidden:
            pass

    async def apply_negative_effect(self, member: discord.Member):
        if member not in eligible_role_effect_members(member.guild):
            return
        role = discord.utils.get(member.guild.roles, name="Grimm's Shield")
        if safe_fun_role(member.guild, role):
            try:
                await member.remove_roles(role)
            except discord.Forbidden:
                pass

    @commands.Cog.listener()
    async def on_ready(self):
        log_message("Grimm cog loaded.")
        send_status("online", "On patrol. Nobody dies on my watch (except Mondays).")

    @commands.command()
    async def protectbloom(self, ctx):
        """Grimm stands guard for Bloom."""
        responses = [
            'Back off. The flower stays safe with me. 🪦🛡️',
            'I’m watching you. Touch Bloom and you deal with me.',
            'Step away from the cutesy one, or meet your fate.',
            "Bloom's under my wing. Move along.",
            "Try anything and you'll face my scythe.",
            "Bloom's singing may be loud, but my threats are louder.",
            'Mess with Bloom and you mess with all of us.',
            "She's annoying, but she's ours. Hands off.",
        ]
        await send_character(ctx, "grimm", self.responses.choose('protectbloom', responses), 'care')
        send_status("active", "Protected Bloom.")

    @commands.command()
    @permission_check("roast")
    @apply_cooldown("roast")
    async def roast(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        burns = [
            f"{member.mention}, you're not even worth the trouble.",
            f'{member.mention}, if I had a nickel for every brain cell you lost, I’d be immortal.',
            f'{member.mention}, some people were born to goon. You were born to be gooned on.',
            f'{member.mention}, I’ve seen skeletons with more backbone than you.',
            f'{member.mention}, you make Curse look polite.',
            f"{member.mention}, keep talking and I'll fall asleep—again.",
            f"{member.mention}, even Bloom can't cheer you up.",
            f"{member.mention}, I'd roast you harder, but I'm lazy.",
        ]
        await send_character(ctx, "grimm", self.responses.choose(("roast", member.id), burns), "angry")
        send_status("active", f"Roasted {member.display_name}")

    @commands.command()
    async def goon(self, ctx):
        responses = [
            'Who called the goon squad? Oh, it was just you.',
            'Goons assemble. And by goons, I mean the rest of you.',
            'This is my squad, you’re just visiting.',
            "Gooning isn't a hobby, it's a lifestyle.",
            'Another meeting of the goon squad? Fine.',
            "You're honorary goons for the next five minutes.",
            'Goon mode activated. Try to keep up.',
            'I lead, you follow. Classic goon dynamics.',
        ]
        await send_character(ctx, "grimm", self.responses.choose('goon', responses), 'cheer')
        send_status("active", "Issued goon decree.")

    @commands.command()
    async def ominous(self, ctx):
        responses = [
            "I hear footsteps... they're yours.",
            'Sometimes I let people think they’re safe.',
            'Death is just a punchline you don’t want to hear.',
            'The shadows whisper your name.',
            'I collect souls like others collect stamps.',
            "Knock knock. It's doom.",
            'Your fate just took a darker turn.',
            'Ever danced with the reaper in the pale moonlight?',
        ]
        await send_character(ctx, "grimm", self.responses.choose('ominous', responses), 'gloom')
        send_status("active", "Dropped an ominous hint.")

    @commands.command(name="grimm_bloom", aliases=["bloom"])
    async def bloom(self, ctx):
        responses = [
            'If you see Bloom, tell her I’m not worried about her. At all. Not even a little. 🖤',
            "She's a handful, but she’s my handful.",
            'Don’t let the cutesy act fool you. She’s the real trouble.',
            "Bloom thinks glitter solves everything. She's wrong.",
            "If Bloom starts a song, I'm leaving the room.",
            "She's the heart of this crew, whether I admit it or not.",
            "Tell Bloom I said hi, but don't make it weird.",
            'Bloom once tried to give me a makeover. Never again.',
        ]
        await send_character(ctx, "grimm", self.responses.choose('bloom', responses), 'care')
        send_status("active", "Talked about Bloom.")

    @commands.command(name="grimm_curse", aliases=["curse"])
    async def curse(self, ctx):
        responses = [
            'That damn cat is up to something again.',
            'If you see Curse, hide the sushi and your pride.',
            "I let Curse think he's in charge sometimes. It keeps the peace.",
            "Curse swiped my tibia yesterday. I'm still mad.",
            'If Curse hisses, just run.',
            'One day Curse will learn manners, but not today.',
            'Bloom spoils that cat. I just tolerate him.',
            "I've seen friendlier ghouls than Curse.",
        ]
        await send_character(ctx, "grimm", self.responses.choose('curse', responses))
        send_status("active", "Mocked Curse.")

    @commands.command()
    async def scythe(self, ctx):
        lines = [
            '⚰️ *Swings the scythe dramatically, but misses on purpose.*',
            '*Polishes the scythe with an ominous sigh.*',
            '*Raises his scythe, then remembers this is a chat room.*',
        ]
        await send_character(ctx, "grimm", self.responses.choose('scythe', lines))

    @commands.command()
    async def shadow(self, ctx):
        lines = [
            '*You feel a cold chill. Grimm winks.*',
            '*The shadows gather briefly around your feet.*',
            '*Grimm emerges from the dark and nods.*',
        ]
        await send_character(ctx, "grimm", self.responses.choose('shadow', lines))

    @commands.command()
    async def flip(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        lines = [
            "{name}, you just got goon-flipped. 😈",
            "Grimm flips a coin for {name}. Somehow it's always bad luck.",
            "{name}, the reaper has officially turned your luck upside down.",
        ]
        await send_character(ctx, "grimm", self.responses.choose("flip", lines).format(name=member.mention))
        send_status("active", f"Flipped off {member.display_name}")

    @commands.command()
    @commands.guild_only()
    async def nickname(self, ctx, member: discord.Member = None):
        """Take a 24h Grimm nickname; only admins may select someone else."""
        member = member or ctx.author
        label = self.responses.choose(("nickname", ctx.guild.id, member.id), GRIMM_NICKNAMES)
        result = await self.nicknames.apply(ctx.guild, ctx.author, member, "grimm", label)
        await send_character(ctx, "grimm", result)

    @commands.command()
    @commands.guild_only()
    async def unnickname(self, ctx, member: discord.Member = None):
        """Undo your Grimm nickname; admins may undo another member's."""
        result = await self.nicknames.clear(ctx.guild, ctx.author, member or ctx.author, "grimm")
        await send_character(ctx, "grimm", result)

    @commands.command()
    async def brood(self, ctx):
        lines = [
            '*broods quietly in a dark corner*',
            '*stares into the void, unimpressed*',
            '*folds his arms and refuses to elaborate*',
        ]
        await send_character(ctx, "grimm", self.responses.choose('brood', lines), 'gloom')

    @commands.command()
    async def bone(self, ctx):
        lines = [
            "You want a bone? I'm using all of mine.",
            'Ask the cat. He keeps stealing them.',
            "These bones are vintage. Look, don't touch.",
        ]
        await send_character(ctx, "grimm", self.responses.choose('bone', lines))

    @commands.command()
    async def doom(self, ctx):
        """Announce an ominous countdown to doom."""
        hours = random.randint(1, 24)
        await send_character(ctx, "grimm", f"Doom arrives in {hours} hours. Or not. We'll see.", "gloom")

    @commands.command()
    async def guard(self, ctx, member: discord.Member | None = None):
        """Grimm stands guard for the specified member."""
        member = member or ctx.author
        lines = [
            "Standing guard for {name}. Nothing gets past me.",
            "The shadows are watching over {name}. You're welcome.",
            "Grimm stands beside {name}, scythe at the ready.",
        ]
        await send_character(ctx, "grimm", self.responses.choose("guard", lines).format(name=member.display_name))

    @commands.command()
    async def haunt(self, ctx, member: discord.Member | None = None):
        """Playfully haunt a user."""
        member = member or ctx.author
        lines = [
            "*haunts {name} for fun*",
            "*a spooky skeleton appears behind {name}, then vanishes*",
            "*Grimm rattles a few bones to give {name} a scare*",
        ]
        await send_character(ctx, "grimm", self.responses.choose("haunt", lines).format(name=member.display_name))

    @commands.command()
    async def shield(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        shields = [
            f'{member.mention}, no harm comes to you on my watch. (Except embarrassment.)',
            f'Stand behind me, {member.mention}. The goon squad’s got you.',
            f'{member.mention}, if anyone messes with you, send them to me.',
            f"I've got your back, {member.mention}. Don't make me regret it.",
            f'Stay close, {member.mention}. I tolerate you.',
            f"{member.mention}, I'm your shield...begrudgingly.",
            f'Anyone crosses you, {member.mention}, they answer to my scythe.',
            f'Consider yourself guarded, {member.mention}. For now.',
        ]
        await send_character(ctx, "grimm", self.responses.choose(("shield", member.id), shields), "care")
        send_status("active", f"Shielded {member.display_name}")

    @commands.Cog.listener()
    async def on_message(self, message):
        if not public_chatter_allowed(message):
            return
        if message.author == self.bot.user or message.author.bot:
            return
        key = (message.guild.id, message.author.id)
        self.user_interactions[key] = self.user_interactions.get(key, 0) + 1
        # The standalone Grimm handler retains its full personality and editable keyword set.
        if (getattr(self.bot, "is_squad_supervisor", False) or getattr(self.bot, "squad_persona", "") == "grimm"
                or message.content.startswith(("!", "*", "?", "~"))):
            return
        lowered = message.content.lower()
        keywords = {
            "bloom": [
                "She's all sunshine and noise.",
                "Bloom means well, I guess.",
            ],
            "curse": [
                "That cat is trouble on four paws.",
                "Curse, put the sushi down.",
            ],
            "grimm": [
                "That's me. What of it?",
                "Yes, yes, I'm the spooky one.",
            ],
        }
        for trigger, responses in keywords.items():
            if trigger in lowered:
                if not await claim_passive(message):
                    return
                line = self.responses.choose(("keyword", trigger), responses)
                await message.channel.send(character_line(message.guild, "grimm", line))
                send_status("active", f"Reacted to {trigger} mention.")
                return

        if "bloom" in lowered and random.random() < 0.18 and await claim_passive(message):
            await message.channel.send(
                "Someone said Bloom? She’s probably off singing again..."
            )
            send_status("active", "Reacted to Bloom mention.")
            return
        elif "curse" in lowered and random.random() < 0.18 and await claim_passive(message):
            await message.channel.send("I told you, don’t trust the cat. Ever.")
            send_status("active", "Reacted to Curse mention.")
            return

        if random.random() < 0.05 and await claim_passive(message):
            grimm_responses = [
                "What now?",
                "I'm not angry, just disappointed... again.",
                "Keep it down. I'm trying to brood.",
                "Don't tell Bloom, but I'm glad you're here.",
                "Curse, stop clawing the furniture.",
                "Sigh. Another day, another bit of chaos.",
            ]
            line = self.responses.choose("ambient", grimm_responses)
            await message.channel.send(character_line(message.guild, "grimm", line))


async def setup(bot: commands.Bot):
    """Load the cog."""
    await bot.add_cog(GrimmCog(bot))
