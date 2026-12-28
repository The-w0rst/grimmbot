from src.gift_schedule import GiftSchedule, gift_badge, gift_preview, run_daily_curses, run_gifts
from src.command_routing import public_chatter_allowed, random_chatter_owner, handle_work_safe_chatter, claim_passive
import discord
from src.curse_effects import CURSE_RESPONSES, CURSE_KEYWORDS
from src.nickname_effects import NicknameEffects, CURSE_NAMES, curse_protected
from src.persona_responses import ResponsePool
from src.custom_emoji import gift_emoji, character_line, send_character
from discord.ext import commands, tasks
import random
import os
import asyncio
from src.logger import log_message
from config.settings import get_env_vars

COG_VERSION = "1.5"

# Environment values are read from the parent process
DISCORD_TOKEN = os.getenv("CURSE_DISCORD_TOKEN")
CURSE_API_KEY_1, CURSE_API_KEY_2, CURSE_API_KEY_3 = get_env_vars(
    "CURSE_API_KEY_1",
    "CURSE_API_KEY_2",
    "CURSE_API_KEY_3",
)


def is_protected(member: discord.Member) -> bool:
    """Check if a member has a role that blocks Curse."""
    return curse_protected(member)


class CurseCog(commands.Cog):
    """CurseBot personality packaged as a Cog. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.cursed_user_id = None
        self.cursed_user_name = None
        self.daily_curses = GiftSchedule()
        self.curse_responses = list(CURSE_RESPONSES)
        self.curse_keywords = {key: list(lines) for key, lines in CURSE_KEYWORDS.items()}
        self.responses = ResponsePool()
        self.nicknames = NicknameEffects()
        self.gifts = [
            {"name": "a bucket of fent", "positive": False},
            {"name": "some fresh sushi", "positive": True},
            {"name": "a cursed hairball", "positive": False},
            {"name": "a shiny fish scale", "positive": True},
            {"name": "a slightly chewed toy mouse", "positive": False},
            {"name": "a jar of ghost peppers", "positive": False},
            {"name": "a mysterious paw print", "positive": False},
            {"name": "a half-empty bottle of catnip", "positive": True},
            {"name": "a tiny scythe keychain", "positive": True},
            {"name": "a worn out scratching post", "positive": False},
            {"name": "a glitter bomb from Bloom", "positive": True},
            {"name": "a sardine-scented candle", "positive": False},
            {"name": "a skeleton shaped cookie", "positive": True},
            {"name": "a bottle of midnight ink", "positive": True},
            {"name": "a creepy lullaby record", "positive": False},
            {"name": "a stack of ominous fortunes", "positive": False},
            {"name": "a black lace collar", "positive": False},
            {"name": "a box of ancient bones", "positive": False},
            {"name": "a cracked mirror shard", "positive": False},
            {"name": "a haunted feather toy", "positive": False},
            {"name": "a whispering seashell", "positive": True},
            {"name": "a mysterious potion vial", "positive": False},
            {"name": "a cursed collar bell", "positive": False},
            {"name": "a pair of glow-in-the-dark eyes", "positive": True},
            {"name": "a bag of shadow dust", "positive": False},
            {"name": "a mini spellbook", "positive": True},
            {"name": "a jar of swirling mist", "positive": False},
            {"name": "a spiky chew toy", "positive": True},
            {"name": "a midnight-blue ribbon", "positive": True},
            {"name": "a scratched-up diary", "positive": False},
            {"name": "a sinister plush bat", "positive": True},
            {"name": "a tattered pirate flag", "positive": False},
            {"name": "a small potion of mischief", "positive": True},
            {"name": "a cursed fortune cookie", "positive": False},
            {"name": "a cracked crystal ball", "positive": False},
            {"name": "a pinch of phantom fur", "positive": False},
            {"name": "a haunted treat bag", "positive": False},
            {"name": "a glow stick stash", "positive": True},
            {"name": "a vial of spooky slime", "positive": False},
            {"name": "a lock of spectral hair", "positive": False},
            {"name": "a weathered treasure map", "positive": True},
            {"name": "a bowl of strange soup", "positive": False},
            {"name": "a ball of tangled yarn", "positive": True},
            {"name": "a rogue lightning bug", "positive": True},
            {"name": "a packet of dry ice", "positive": False},
            {"name": "a cat-shaped voodoo doll", "positive": False},
            {"name": "a cursed sticker pack", "positive": False},
            {"name": "a gnarled tree branch", "positive": False},
            {"name": "a bag of sour candy", "positive": True},
            {"name": "an ominous black envelope", "positive": False},
        ]
        # Additional curses that administrators can inflict. These only tweak
        # nicknames or roles and never ban or kick a user.
        self.admin_curses = list(CURSE_NAMES)
        self.positive_gift_responses = [
            "Curse reluctantly gives you {gift}.",
            "With a sly grin, Curse drops {gift} in your lap.",
            "Curse acts indifferent but slides you {gift}.",
        ]
        self.negative_gift_responses = [
            "Curse hisses and tosses {gift} at you.",
            "You get {gift}. Curse smirks wickedly.",
            "Curse dumps {gift} on you with a laugh.",
        ]

        self.fent_player_responses = [
            "pretends to vanish in the cartoon cloud for {minutes} minute(s) (cosmetic only).",
            "pretends to nap for {minutes} minute(s) (cosmetic only).",
            "pretends to be shadow-banned for {minutes} minute(s) (cosmetic only; no timeout or mute).",
            "pretends to fade into the mist for {minutes} minute(s) (cosmetic only).",
            "pretends to disappear for {minutes} minute(s) (cosmetic only).",
        ]

        self.fent_bot_responses = [
            "wheezes but is glad to already be dead.",
            "chuckles from beyond the grave.",
            "shrugs off the cloud—perks of undeath.",
            "mumbles that the afterlife smells better than this.",
            "laughs about undead immunity.",
        ]

        # Responses from each character when a fent party succeeds
        self.fent_party_success = {
            "Curse": [
                "*hisses with delight* That's how you party in style!",
                "Curse purrs wickedly: 'The cloud thickens nicely.'",
                "The cat cackles: 'Hope you're ready for chaos!'",
                "Curse's eyes gleam: 'Now this is a real celebration!'",
                "He flicks his tail: 'Breathe deep, mortals!'",
                "Curse snickers: 'May the haze guide your dreams.'",
                "'Enjoy the trip, friends,' he meows sarcastically.",
                "Curse twirls the empty bucket: 'Clouds up, cares down!'",
                "'Don't blame me if you wake up different,' he warns.",
                "The cat lounges, satisfied: 'Best party ever.'",
            ],
            "Bloom": [
                "Bloom twirls with excitement: 'Woohoo! Sparkly fog party!'",
                "'Yay! Let's dance in the mist!' Bloom squeals.",
                "She claps her hands: 'This cloud is spicy but fun!'",
                "'Who knew chaos could be so colorful?' she giggles.",
                "Bloom giggles: 'I love the tingly feeling!'",
                "She waves glow sticks: 'Fent rave time!'",
                "'Hold your breath and strike a pose!' Bloom cheers.",
                "Bloom winks: 'Best. Party. Ever!'",
                "'Let's turn this haze into a musical number!' she laughs.",
                "She hugs everyone: 'Fent friends forever!'",
            ],
            "Grimm": [
                "Grimm groans: 'Why'd you say yes? This won't end well.'",
                "'Great,' he mutters, 'ghosts and fent—perfect combo.'",
                "The skeleton cracks a grin: 'At least it's lively.'",
                "'Stay behind me if you start seeing double,' he warns.",
                "Grimm twirls his scythe: 'Let's hope no one dies... again.'",
                "He chuckles darkly: 'Chaos suits you all.'",
                "'This fog better not corrode my bones,' he complains.",
                "Grimm nods begrudgingly: 'Fine, let's party.'",
                "'Hold onto your souls, folks,' he says with a smirk.",
                "'Never thought I'd party in a fent cloud,' he muses.",
            ],
        }

        # Responses from each character when a fent party fails
        self.fent_party_fail = {
            "Curse": [
                "Curse grumbles, ears flattening. 'Fine, keep it.'",
                "'Party pooper,' he mutters, swiping at the bucket.",
                "He hisses in annoyance: 'You ruined my fun.'",
                "Tail twitching, Curse sulks. 'Whatever, your loss.'",
                "'No haze, no craze,' he scoffs, stalking away.",
                "Curse flicks his whiskers. 'I guess the night's dull.'",
                "He growls softly: 'Next time I'm not asking.'",
                "'Buzzkill,' the cat yawns, curling up.",
                "'You can't handle greatness,' he sneers.",
                "Curse sighs dramatically. 'Fine, maybe later.'",
            ],
            "Bloom": [
                "Bloom pouts: 'Aww, no crazy cloud fun?'",
                "'I brought glitter for nothing,' she sighs.",
                "She shrugs with a smile: 'Maybe another time!'",
                "'Buzzkill, but okay,' Bloom chirps halfheartedly.",
                "Bloom sighs: 'Guess I'll save my dance moves.'",
                "'Fine, I'll just drink bubble tea alone,' she mumbles.",
                "Bloom twirls a ribbon and shrugs: 'Party's canceled!'",
                "'No haze, no raise,' she jokes weakly.",
                "Bloom hugs the bucket: 'I'll keep this safe then!'",
                "She smiles brightly: 'Next time we'll go wild!'",
            ],
            "Grimm": [
                "Grimm nods approvingly: 'Wise choice. Clouds are trouble.'",
                "'Finally, someone with sense,' he says dryly.",
                "The skeleton crosses his arms: 'I prefer clean air anyway.'",
                "'Party's off? Good. Saves me a headache,' he grunts.",
                "He smirks: 'Afraid of a little haze?'",
                "Grimm shrugs: 'Maybe next time you'll be braver.'",
                "He taps his skull: 'Keeping your wits is never bad.'",
                "'No cloud, no chaos. Works for me,' he remarks.",
                "Grimm sighs in relief: 'My bones thank you.'",
                "'Maybe later then,' he says, already walking away.",
            ],
        }
        self.pick_daily_cursed.start()
        self.daily_gift.start()

    # Poll for the noon-UTC occurrence, allowing one catch-up after today's noon.
    async def cog_unload(self):
        self.pick_daily_cursed.cancel()
        self.daily_gift.cancel()

    @tasks.loop(minutes=1)
    async def pick_daily_cursed(self):
        await run_daily_curses(
            self.bot,
            lambda guild: self.responses.choose(("daily-curse", guild.id), self.admin_curses),
            is_protected, schedule=self.daily_curses,
        )

    @tasks.loop(minutes=1)
    async def daily_gift(self):
        """Give each guild a random gift at noon UTC once per day."""
        await run_gifts(self.bot, "curse", self._deliver_gift, schedule=self.daily_curses, select=self._select_gift)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def giftpreview(self, ctx):
        """Preview the daily gift and curse without changing any saved effects."""
        await gift_preview(ctx, "curse", self.gifts,
                           curse_names=self.admin_curses, protected=is_protected)

    def _select_gift(self, guild, recipient):
        return random.choice(self.gifts)

    async def _deliver_gift(self, guild, channel, recipient, gift=None):
        gift = gift if gift is not None else self._select_gift(guild, recipient)
        if gift["positive"]:
            line = random.choice(self.positive_gift_responses)
        else:
            line = random.choice(self.negative_gift_responses)
        await channel.send(
            f"{gift_emoji(guild, 'curse')} {recipient.display_name}, " + line.format(gift=gift["name"]) + gift_badge(gift),
            allowed_mentions=discord.AllowedMentions.none(),
        )

        if gift["name"] == "a bucket of fent":
            await channel.send(
                f"{recipient.display_name}, start a *fictional* chaos-party scene? (yes/no) "
                "No actual member restrictions or role changes."
            )

            def check(m: discord.Message) -> bool:
                return (
                    m.author == recipient
                    and m.channel == channel
                    and m.content.lower() in ["yes", "no", "y", "n"]
                )

            try:
                msg = await self.bot.wait_for("message", timeout=30.0, check=check)
                answer = msg.content.lower().startswith("y")
            except asyncio.TimeoutError:
                answer = False

            if answer:
                await channel.send(
                    "😼 Curse hurls the bucket into the air! A cloud of fent fills the room."
                )
                for character in ["Curse", "Bloom", "Grimm"]:
                    await channel.send(
                        random.choice(self.fent_party_success[character])
                    )
                for member in guild.members:
                    if member.status == discord.Status.offline:
                        continue
                    if random.random() < 0.5:
                        if member.bot:
                            await channel.send(
                                f"{member.display_name} {random.choice(self.fent_bot_responses)}"
                            )
                        else:
                            minutes = random.randint(1, 3)
                            await channel.send(
                                f"{member.display_name} "
                                f"{random.choice(self.fent_player_responses).format(minutes=minutes)}"
                            )
            else:
                await channel.send(f"{recipient.display_name} keeps the bucket...")
                for character in ["Curse", "Bloom", "Grimm"]:
                    await channel.send(random.choice(self.fent_party_fail[character]))
                    if random.random() < 0.5:
                        minutes = random.randint(1, 3)
                        await channel.send(
                            f"{recipient.display_name} "
                            f"{random.choice(self.fent_player_responses).format(minutes=minutes)}"
                        )

    @commands.Cog.listener()
    async def on_ready(self):
        log_message("Curse cog loaded.")

    @commands.Cog.listener()
    async def on_message(self, message):
        if not public_chatter_allowed(message):
            return
        if message.author == self.bot.user or message.author.bot:
            return
        if getattr(self.bot, "is_squad_supervisor", False) or message.content.startswith(("!", "*", "?", "~")):
            return
        if await handle_work_safe_chatter(message, "curse"):
            return
        lowered = message.content.lower()
        daily = self.daily_curses.get(message.guild.id)
        manual = self.nicknames.ledger.get(message.guild.id, message.author.id, persona="curse")
        if ((daily and daily[0] == message.author.id) or manual) and not is_protected(message.author) and random.random() < 0.2:
            if not await claim_passive(message):
                return
            line = f"{message.author.display_name}, {self.responses.choose('cursed-banter', self.curse_responses)}"
            await message.channel.send(character_line(message.guild, "curse", line))
            return
        for trigger in sorted(self.curse_keywords, key=len, reverse=True):
            responses = self.curse_keywords[trigger]
            if trigger in lowered:
                if not await claim_passive(message):
                    return
                line = self.responses.choose(("keyword", trigger), responses)
                await message.channel.send(character_line(message.guild, "curse", line))
                return
        if random_chatter_owner(message.id) == "curse" and await claim_passive(message):
            line = self.responses.choose("ambient", [
                "The sushi tax is due.",
                "I knocked something off the counter. You saw nothing.",
                "I have reviewed the vibes. Unacceptable. Continue.",
                "I could be napping instead.",
                "Someone bring tuna. This is official cat business.",
            ])
            await message.channel.send(character_line(message.guild, "curse", line))

    async def _apply_curse(self, ctx, member, *, grant_cursed_role=False):
        """Use the original 50 curse names as reversible 24-hour cosmetic effects."""
        if member.bot or is_protected(member):
            await send_character(ctx, "curse", f"{member.display_name} is protected from curses.")
            return
        curse = self.responses.choose(("curse", ctx.guild.id, member.id), self.admin_curses)
        result = await self.nicknames.apply(ctx.guild, ctx.author, member, "curse", curse, grant_cursed_role=grant_cursed_role)
        await send_character(ctx, "curse", result)

    async def _clear_curse(self, ctx, member):
        result = await self.nicknames.clear(ctx.guild, ctx.author, member, "curse")
        await send_character(ctx, "curse", result)

    @commands.command(aliases=["admin_curse"])
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def curse(self, ctx, member: discord.Member):
        """Admin: give a member a random harmless 24h nickname curse."""
        await self._apply_curse(ctx, member)

    @commands.command()
    async def whois_cursed(self, ctx):
        """List the active named curses in this server."""
        records = self.nicknames.ledger.list(ctx.guild.id, persona="curse") if ctx.guild else []
        lines = [f"{r['display_name']}: **{r['label']}**" for r in records[:20]]
        daily = self.daily_curses.get(ctx.guild.id) if ctx.guild else None
        if daily:
            lines.append(f"Daily curse: {daily[1]} — **{daily[2]}**")
        await ctx.send("Active curses:\n" + "\n".join(lines) if lines else "No one's cursed. Weak.")

    @commands.command()
    async def sushi(self, ctx):
        """Demand sushi from the sacred tuna guardian."""
        line = self.responses.choose("sushi", self.curse_keywords.get("sushi", []) + ["You're not worthy of the sacred tuna."])
        await send_character(ctx, "curse", line)

    @commands.command()
    async def flick(self, ctx):
        """Watch Curse flick his tail."""
        await send_character(ctx, "curse", self.responses.choose("flick", [
            "*flicks tail in mild contempt*", "*tail twitches with escalating judgment*",
            "*swishes tail and knocks over your imaginary dignity*", "*one annoyed tail flick. That is your warning.*",
        ]))

    @commands.command()
    async def insult(self, ctx):
        """Receive a randomized insult, without consecutive repeats."""
        await send_character(ctx, "curse", self.responses.choose("insult", self.curse_responses + [
            "You're the reason instructions exist.", "If I had feelings, you'd hurt them.",
            "You bring shame to sushi lovers everywhere.", "Your aura is soggy cardboard.",
        ]))

    @commands.command()
    async def hiss(self, ctx):
        """Ask Curse to hiss."""
        await send_character(ctx, "curse", self.responses.choose("hiss", [
            "Hissss! Keep your distance.", "*hisses like a malfunctioning kettle*",
            "HSSSS. The tuna is under my protection.", "*ears flatten* You have been warned.",
        ]))

    @commands.command()
    async def scratch(self, ctx, member: discord.Member = None):
        """Playfully scratch someone."""
        member = member or ctx.author
        line = self.responses.choose("scratch", [
            "*scratches {name} just because*", "*leaves one tiny claw mark on {name}'s pride*",
            "*dramatically swats {name}'s sleeve*", "*boops {name} with a suspiciously sharp paw*",
        ])
        await send_character(ctx, "curse", line.format(name=member.display_name))

    @commands.command()
    @commands.guild_only()
    async def pet(self, ctx):
        """Attempt to pet Curse."""
        outcome = random.random()
        if outcome < 0.33:
            await ctx.send(
                "😼 Curse sends up an imaginary chaos cloud! Roleplay only; nobody is muted, timed out, or shadow-banned."
            )
            for member in ctx.guild.members:
                if member == self.bot.user:
                    continue
                if member.status == discord.Status.offline:
                    continue
                if random.random() < 0.5:
                    if member.bot:
                        await ctx.send(
                            f"{member.display_name} {random.choice(self.fent_bot_responses)}"
                        )
                    else:
                        minutes = random.randint(1, 3)
                        await ctx.send(
                            f"{member.display_name} "
                            f"{random.choice(self.fent_player_responses).format(minutes=minutes)}"
                        )
        elif outcome < 0.66:
            await ctx.send("😼 *purrs softly* Maybe I'll spare you... for now.")
        else:
            if is_protected(ctx.author):
                await ctx.send(f"{ctx.author.display_name} is protected from curses.")
                return
            await self._apply_curse(ctx, ctx.author, grant_cursed_role=True)

    @commands.command()
    @commands.guild_only()
    async def curse_me(self, ctx):
        """Opt in to a random cosmetic nickname curse."""
        await self._apply_curse(ctx, ctx.author)

    @commands.command()
    @commands.guild_only()
    async def uncurse_me(self, ctx):
        """Remove your own nickname curse and restore your old nickname."""
        await self._clear_curse(ctx, ctx.author)

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def uncurse(self, ctx, member: discord.Member):
        """Admin: undo a member's nickname curse."""
        await self._clear_curse(ctx, member)

    @commands.command()
    async def hairball(self, ctx):
        """Share a lovely hairball."""
        line = self.responses.choose("hairball", self.curse_keywords.get("hairball", []) + ["*coughs up a hairball on your shoes*"])
        await send_character(ctx, "curse", line)

    @commands.command()
    async def pounce(self, ctx, member: discord.Member = None):
        """Pounce on someone."""
        member = member or ctx.author
        line = self.responses.choose("pounce", [
            "*pounces on {name} unexpectedly*", "*launches from the shadows at {name}*",
            "*ambushes {name}'s shoelaces*", "*lands beside {name}, pretending that was intentional*",
        ])
        await send_character(ctx, "curse", line.format(name=member.display_name))

    @commands.command()
    async def nap(self, ctx):
        """Announce that Curse is taking a nap."""
        line = self.responses.choose("nap", self.curse_keywords.get("nap", []) + ["Curling up for a nap. Don't bother me."])
        await send_character(ctx, "curse", line)

    @commands.command(name="list_curses")
    async def list_curses(self, ctx):
        """List available admin curses."""
        curses_text = ", ".join(self.admin_curses)
        await ctx.send("Available curses: " + curses_text)


async def setup(bot: commands.Bot):
    """Load the cog."""
    await bot.add_cog(CurseCog(bot))
