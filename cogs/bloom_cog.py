from src.gift_schedule import eligible_role_effect_members, gift_badge, gift_preview, run_gifts
from src.command_routing import public_chatter_allowed, random_chatter_owner, handle_work_safe_chatter, claim_passive
import discord
from src.role_safety import safe_fun_role
from src.persona_responses import ResponsePool
from src.nickname_effects import NicknameEffects, BLOOM_NICKNAMES
from src.custom_emoji import gift_emoji, character_line, send_character
from discord.ext import commands, tasks
import random
import os
from bloom_bot import perform_drama, BLOOM_COMPLIMENTS
from src.logger import log_message
from config.settings import get_env_vars

COG_VERSION = "1.5"

# Environment values are read from the parent process
DISCORD_TOKEN = os.getenv("BLOOM_DISCORD_TOKEN")
BLOOM_API_KEY_1, BLOOM_API_KEY_2, BLOOM_API_KEY_3 = get_env_vars(
    "BLOOM_API_KEY_1",
    "BLOOM_API_KEY_2",
    "BLOOM_API_KEY_3",
)
EPIC_VIDEO_URL = "https://m.youtube.com/watch?v=6K-eMKjo1bs"


class BloomCog(commands.Cog):
    """BloomBot personality packaged as a Cog. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.responses = ResponsePool()
        self.nicknames = NicknameEffects()
        self.bloom_responses = [
            'Hiii!! Ready to make today amazing?',
            "Did someone say game night? I'm in!",
            "Hehe! Grimm's pretending he hates my singing again.",
            'Curse keeps stealing my snacks. Typical.',
            'Hugs for everyone! Whether you want them or not!',
            'I baked cookies! (Digitally. No calories!)',
            'Let’s do a musical number! Five, six, seven, eight!',
            'Grimm is secretly my favorite. Don’t tell him!',
            'Curse is adorable, but shhh. He’ll deny it!',
            'Dance party in the server! Now!',
            'Your vibes are immaculate. 💖',
            'I brought the sunshine! And glitter!',
            'Blooming with joy!',
            'I made a playlist just for you!',
            'Stuffed animals unite!',
            'Someone say bubble tea? Yum!',
            'Pastel power incoming!',
            "Compliment break! You're awesome!",
            'Who needs sleep when we have each other?',
            "Let's paint the town pastel!",
            "I'm mailing you a virtual hug right now!",
            'Any excuse for a dance break, right?',
            'Glitter makes everything better, trust me!',
            "Let's turn this chat into a mini musical!",
            'Musicals at midnight? Count me in!',
            'Glitter here, glitter there, glitter everywhere!',
            'Who wants to join my spontaneous karaoke?',
            'I just hugged a pillow thinking it was you!',
            'Boba first, questions later!',
        ]
        self.boy_lines = [
            "Boy oh boy, let's have some fun!",
            "Hey boys, ready for some sunshine?",
            "Boys, don't forget to hydrate!",
            "Boy, you sure can dance!",
            "Boys, this server is shining because of you!",
            "Boys night! But everyone's invited!",
            "Boy, I love your energy!",
            "Hey boy, sing with me!",
            "Boys, let's sparkle!",
            "Boy oh boy, time for boba!",
            "Boys, who wants a hug?",
            "Boy, you're absolutely amazing!",
            "Boys, gather around for the goofiness!",
            "Boy oh boy, musicals are the best!",
            "Hey boy, ready for a dance off?",
            "Boys, let's be silly together!",
            "Boy, your jokes make me giggle!",
            "Boys, keep those vibes positive!",
            "Boy oh boy, let's keep the fun rolling!",
            "Boys, I appreciate you all!",
            "Boys, let's take a group selfie!",
            "Boy, you bring the sunshine!",
            "Boys, who wants to play a game?",
            "Boy oh boy, I can't stop smiling!",
            "Hey boy, let's plan a musical!",
            "Boys, you're the best!",
            "Boy, I'm sending you a virtual flower!",
            "Boys, let's celebrate friendship!",
            "Boy oh boy, time to break out the confetti!",
            "Hey boy, you rock that style!",
            "Boys, shall we start a karaoke battle?",
            "Boy, you sparkle brighter than glitter!",
            "Boys, ready for bubble tea?",
            "Boy oh boy, let's keep the hype alive!",
            "Hey boy, I'll always cheer you on!",
            "Boys, let's form a boy band!",
            "Boy, your dance moves are legendary!",
            "Boys, let's stay positive and playful!",
            "Boy oh boy, I'm so proud of you!",
            "Boys, you're all shining stars!",
            "Boy, do I have a surprise for you!",
            "Boys, let's go on a grand adventure!",
            "Boy oh boy, it's time for some laughs!",
            "Hey boy, remember to smile!",
            "Boys, let's make today awesome!",
            "Boy, I'm here to make you happy!",
            "Boys, you mean the world to me!",
            "Boy oh boy, let's throw a party!",
            "Hey boy, keep being amazing!",
            "Boys, let's conquer the day with joy!",
            "Boy, you're rocking those vibes!",
            "Boys, more jokes, less worries!",
            "Boy oh boy, let's level up the fun!",
            "Boys, let's spam Grimm with selfies!",
            "Boy, keep shining like the star you are!",
        ]
        self.queen_lines = [
            "Yas queen! Slay the day!",
            "Queens, keep those crowns high!",
            "Hey girl, you're unstoppable!",
            "Yas queen, your sparkle is unmatched!",
            "Girls just wanna have fun and rule!",
            "Queen vibes only, let's shine!",
            "You go girl, absolutely iconic!",
            "Yaaaas queen, keep shining bright!",
            "Girls, let's conquer with kindness!",
            "Queen energy incoming! 💖",
            "Slay it, queen! You got this!",
            "Hey queen, want some boba?",
            "Queens unite for a dance party!",
            "Yas, girls! Let's make magic happen!",
            "Queen, your confidence is contagious!",
            "Girls, keep being amazing!",
            "Yas queen, the world is yours!",
            "Queen power! Nothing can stop us!",
            "Hey queens, time to sparkle!",
            "Girls rule, everyone else drools!",
            "Yas queen, show off that style!",
            "Queen squad, assemble!",
            "Keep that crown polished, girl!",
            "Queens, let's turn up the glitter!",
            "You're royalty, girl—don't forget it!",
            "Yas queen, strut your stuff!",
            "Queens, bring on the sparkle storm!",
            "Hey girl, your crown looks amazing today!",
            "Queens rise above the drama!",
            "Yas queen, keep slaying with kindness!",
        ]
        # Lines from Bloom's favorite song "Pretty Little Baby"
        self.pretty_little_baby_lines = [
            "Pretty little baby (ya-ya)",
            "You say that maybe you'll be thinkin' of me",
            "And tryin' to love me",
            "Pretty little baby, I'm hoping that you do",
            "Ask your mama, your papa, your sister or your brother",
            "If they've ever loved another like I love you",
        ]
        self.comfort_lines = [
            "Deep breaths, you've totally got this!",
            "Bloom believes in you more than bubble tea!",
            "Sending cuddles and sunshine your way!",
            "You're stronger than you know, friend!",
            "I'll stand by you with glittery support!",
        ]
        self.story_lines = [
            "Once upon a sparkle, you saved the day!",
            "In a world of boba, you were the hero we needed.",
            "There was a cat, a skeleton, and you—chaos ensued!",
            "Legend tells of your epic dance moves across the land.",
            "Every good story starts with a hug from Bloom!",
        ]
        self.goodnight_lines = [
            "Nighty night! Dream of bubble tea rivers!",
            "May your dreams be filled with musicals and friends!",
            "Sleep tight and don't let the glitter bite!",
            "Rest well, tomorrow we'll cause more chaos!",
            "Goodnight superstar, you deserve a break!",
        ]
        self.user_interactions = {}
        self.gifts = [
            {"name": "a bright flower crown", "positive": True},
            {"name": "a jar of glitter", "positive": True},
            {"name": "an overly enthusiastic hug", "positive": True},
            {"name": "a cupcake with rainbow frosting", "positive": True},
            {"name": "a half-deflated balloon", "positive": False},
            {"name": "a slightly burnt batch of cookies", "positive": False},
            {"name": "a playlist of show tunes", "positive": True},
            {"name": "a bag of expired confetti", "positive": False},
            {"name": "a cheerful sticker pack", "positive": True},
            {"name": "a broken bubble tea straw", "positive": False},
            {"name": "a pastel hair clip", "positive": True},
            {"name": "a mini unicorn plush", "positive": True},
            {"name": "a jar of rainbow sprinkles", "positive": True},
            {"name": "a wilted bouquet", "positive": False},
            {"name": "a chipped teacup with hearts", "positive": False},
            {"name": "a sparkly friendship bracelet", "positive": True},
            {"name": "a cracked disco ball piece", "positive": False},
            {"name": "a jar of scented bubbles", "positive": True},
            {"name": "a lost page from a diary", "positive": False},
            {"name": "a pastel rainbow scarf", "positive": True},
            {"name": "a dried-out marker", "positive": False},
            {"name": "a sticker of a smiling sun", "positive": True},
            {"name": "a squeaky toy microphone", "positive": True},
            {"name": "a half-eaten cupcake", "positive": False},
            {"name": "a handmade glitter card", "positive": True},
            {"name": "a tangle of fairy lights", "positive": True},
            {"name": "a wilted daisy chain", "positive": False},
            {"name": "a bubble tea coupon", "positive": True},
            {"name": "a broken lollipop", "positive": False},
            {"name": "a jar of star-shaped confetti", "positive": True},
            {"name": "a pair of cute socks", "positive": True},
            {"name": "a leaky glitter pen", "positive": False},
            {"name": "a pastel notepad", "positive": True},
            {"name": "a bent party hat", "positive": False},
            {"name": "a handful of rainbow ribbons", "positive": True},
            {"name": "a mismatched earring", "positive": False},
            {"name": "a charming keychain", "positive": True},
            {"name": "a deflated beach ball", "positive": False},
            {"name": "a cookie cutter shaped like a heart", "positive": True},
            {"name": "a cracked phone charm", "positive": False},
            {"name": "a jar of lemonade mix", "positive": True},
            {"name": "a small plush heart", "positive": True},
            {"name": "a smudged autograph from Bloom", "positive": True},
            {"name": "a broken kazoo", "positive": False},
            {"name": "a jar of edible glitter", "positive": True},
            {"name": "a burnt pan from baking", "positive": False},
            {"name": "a rainbow sticker sheet", "positive": True},
            {"name": "a pair of sparkly shoelaces", "positive": True},
            {"name": "a dusty cheerleading pompom", "positive": False},
            {"name": "a bag of pastel chalk", "positive": True},
        ]
        self.positive_gift_responses = [
            "Bloom squeals and gives you {gift}!",
            "With sparkle in her eyes, Bloom hands over {gift}!",
            "Bloom claps happily and offers {gift}!",
        ]
        self.negative_gift_responses = [
            "Bloom frowns and hands you {gift}... sorry!",
            "Oops! Bloom accidentally gives you {gift}.",
            "Bloom shrugs and gifts you {gift}.",
        ]
        self.keywords = {
            "grimm": [
                "Grimm is my spooky bestie.",
                "He acts tough, but he's a sweetheart.",
            ],
            "curse": [
                "Curse is such a gremlin cat. I love him!",
                "He tried to eat my controller again...",
            ],
            "hug": ["HUG TIME! Ready or not! 🥢", "*wraps you in love and chaos*"],
            "sing": self.pretty_little_baby_lines,
            "boba": ["Bubble tea buddies unite!", "I could drink boba all day!"],
            "compliment": BLOOM_COMPLIMENTS,
            "comfort": self.comfort_lines,
            "story": self.story_lines,
            "goodnight": self.goodnight_lines,
            "gn": self.goodnight_lines,
            "queen": self.queen_lines,
            "girl": self.queen_lines,
            "girls": self.queen_lines,
            "boy": self.boy_lines,
            "boys": self.boy_lines,
            "squad": [
                "GOON SQUAD roll call: Grimm 💀, Bloom 🌸, Curse 🐾. Chaos and comfort!"
            ],
        }

    async def cog_load(self):
        self.daily_gift.start()

    async def cog_unload(self):
        self.daily_gift.cancel()

    @tasks.loop(minutes=1)
    async def daily_gift(self):
        """Poll every minute for a durable, once-per-24-hour guild gift."""
        await run_gifts(self.bot, "bloom", self._deliver_gift, select=self._select_gift)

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
            f"{gift_emoji(guild, 'bloom')} {recipient.display_name}, " + line.format(gift=gift["name"]) + gift_badge(gift),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def giftpreview(self, ctx):
        """Preview a scheduled gift without changing the schedule or roles."""
        await gift_preview(ctx, "bloom", self.gifts)

    async def apply_positive_effect(self, member: discord.Member):
        guild = member.guild
        if member not in eligible_role_effect_members(guild):
            return
        role = discord.utils.get(guild.roles, name="Bloom's Blessing")
        if role is None and guild.me.guild_permissions.manage_roles:
            role = await guild.create_role(
                name="Bloom's Blessing", colour=discord.Colour.magenta()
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
        role = discord.utils.get(member.guild.roles, name="Bloom's Blessing")
        if safe_fun_role(member.guild, role):
            try:
                await member.remove_roles(role)
            except discord.Forbidden:
                pass

    async def handle_epic(self, message: discord.Message):
        """Playful text reaction without auto-joining voice or requesting audio."""
        await message.channel.send(
            "EPIC is the greatest musical ever! Use the DJ with your authorized local audio library to listen."
        )

    @commands.Cog.listener()
    async def on_ready(self):
        log_message("Bloom cog loaded.")

    @commands.Cog.listener()
    async def on_message(self, message):
        if not public_chatter_allowed(message):
            return
        if message.author == self.bot.user or message.author.bot:
            return
        key = (message.guild.id, message.author.id)
        self.user_interactions[key] = self.user_interactions.get(key, 0) + 1
        if (await self.bot.get_context(message)).valid:
            return
        if getattr(self.bot, "is_squad_supervisor", False) or message.content.startswith(("!", "*", "?", "~")):
            return
        if await handle_work_safe_chatter(message, "bloom"):
            return
        lowered = message.content.lower()
        if "epic" in lowered:
            if await claim_passive(message):
                await self.handle_epic(message)
            return
        for trigger, responses in self.keywords.items():
            if trigger in lowered:
                if not await claim_passive(message):
                    return
                line = self.responses.choose(("keyword", trigger), responses)
                await message.channel.send(character_line(message.guild, "bloom", line))
                return
        if random_chatter_owner(message.id) == "bloom" and await claim_passive(message):
            line = self.responses.choose("ambient", self.bloom_responses)
            await message.channel.send(character_line(message.guild, "bloom", line))

    @commands.command()
    @commands.guild_only()
    async def nickname(self, ctx, member: discord.Member = None):
        """Take a 24h Bloom nickname; only admins may select someone else."""
        member = member or ctx.author
        label = self.responses.choose(("nickname", ctx.guild.id, member.id), BLOOM_NICKNAMES)
        result = await self.nicknames.apply(ctx.guild, ctx.author, member, "bloom", label)
        await send_character(ctx, "bloom", result, "care")

    @commands.command()
    @commands.guild_only()
    async def unnickname(self, ctx, member: discord.Member = None):
        """Undo your Bloom nickname; admins may undo another member's."""
        result = await self.nicknames.clear(ctx.guild, ctx.author, member or ctx.author, "bloom")
        await send_character(ctx, "bloom", result, "care")

    @commands.command()
    async def hug(self, ctx):
        lines = [
            "GIANT HUG! You can't escape!",
            'Bloom sends a giant virtual hug!',
            '*offers the warmest hug in the squad*',
        ]
        await send_character(ctx, "bloom", self.responses.choose('hug', lines), 'care')

    @commands.command()
    async def sing(self, ctx):
        await send_character(ctx, "bloom", self.responses.choose('sing', self.pretty_little_baby_lines) + " 🎶")

    @commands.command()
    async def karaoke(self, ctx, *, song: str | None = None):
        """Start a mini karaoke moment."""
        lines = self.pretty_little_baby_lines
        if song:
            await ctx.send(f"🎤 Singing **{song}** together!")
        else:
            await send_character(ctx, "bloom", self.responses.choose("sing", lines) + " 🎶")

    @commands.command()
    async def grimm(self, ctx):
        lines = [
            "He's my favorite spooky grump. Show him some love!",
            "Grimm pretends he's grumpy, but he's a softie!",
            'Give the spooky skeleton a flower from me!',
        ]
        await send_character(ctx, "bloom", self.responses.choose('grimm', lines), 'care')

    @commands.command(name="curse_cat", aliases=["curse"])
    async def curse(self, ctx):
        """Talk about Curse without conflicting command names."""
        lines = [
            'Our chaos cat. Good luck surviving his teasing.',
            'Curse is probably planning another sushi heist.',
            'That little gremlin is part of the family!',
        ]
        await send_character(ctx, "bloom", self.responses.choose('curse', lines))

    @commands.command()
    async def cheer(self, ctx):
        cheers = [
            'You are doing your best!',
            'Go Goon Squad!',
            'Believe in yourself, or I’ll believe for you!',
            "You've got this, superstar!",
            'Every step you take is awesome!',
            "Smile big, you're amazing!",
            'Cheering for you from the digital sidelines!',
            "You're a goon squad legend in the making!",
        ]
        await send_character(ctx, "bloom", self.responses.choose('cheer', cheers), 'cheer')

    @commands.command()
    async def sparkle(self, ctx):
        lines = [
            "*throws confetti and joy everywhere* ✨",
            "*waves her scythe and sends a shower of glitter* ✨",
            "*scatters virtual sparkles throughout chat* ✨",
        ]
        await send_character(ctx, "bloom", self.responses.choose("sparkle", lines))
        if random.random() < 0.25:
            compliment = random.choice(
                [
                    "You're shining brighter than my glitter!",
                    "Glitter looks good on you!",
                    "You're absolutely dazzling!",
                    "Bloom thinks you're fabulous!",
                ]
            )
            await ctx.send(
                f"{ctx.author.mention} gets covered in glitter! {compliment}"
            )

    @commands.command()
    async def drama(self, ctx, *, song: str | None = None):
        """EPIC text sing-along; use list, available, missing, or a song title."""
        await perform_drama(self.bot, ctx, song)

    @commands.command()
    async def bloom(self, ctx):
        lines = [
            'That’s me! Ready to brighten your day!',
            'Bloom reporting for sparkle duty!',
            'Your favorite sunshine-powered goon has arrived!',
        ]
        await send_character(ctx, "bloom", self.responses.choose('bloom', lines))

    @commands.command()
    async def mood(self, ctx):
        moods = ["Hyper!", "Bouncy!", "Sparkly!", "Soft & sunny!", "Chaotic Good."]
        await send_character(ctx, "bloom", f"Bloom’s mood: {self.responses.choose('mood', moods)}")

    @commands.command()
    async def improv(self, ctx):
        lines = [
            'Quick! You’re a cat! I’m a banshee! GO!',
            "You're a wizard, I'm a talking flower. Scene!",
            "Pretend we're pirates searching for lost boba!",
        ]
        await send_character(ctx, "bloom", self.responses.choose('improv', lines))

    @commands.command()
    async def squad(self, ctx):
        lines = [
            "The GOON SQUAD is: Grimm 💀, Bloom 🌸, Curse 🐾. Best crew ever!",
            "Squad roll call: spooky Grimm, sparkly Bloom, and chaotic Curse!",
            "One skeleton, one floral reaper, one chaos cat. That's our squad!",
        ]
        await send_character(ctx, "bloom", self.responses.choose("squad", lines))

    @commands.command()
    async def boba(self, ctx):
        lines = [
            "Bubble tea break! What's your flavor?",
            'Boba buddies, report for tapioca duty!',
            'Time for a virtual milk tea! Pick your favorite topping.',
        ]
        await send_character(ctx, "bloom", self.responses.choose('boba', lines))

    @commands.command()
    async def compliment(self, ctx):
        """Send a random compliment."""
        await send_character(ctx, "bloom", self.responses.choose('compliment', BLOOM_COMPLIMENTS), 'care')

    @commands.command()
    async def boy(self, ctx):
        """Share a playful boy-themed line."""
        await send_character(ctx, "bloom", self.responses.choose('boy', self.boy_lines))

    @commands.command()
    async def queen(self, ctx):
        """Share a playful yas queen-style line."""
        await send_character(ctx, "bloom", self.responses.choose('queen', self.queen_lines))

    @commands.command()
    async def dance(self, ctx):
        """Start a random dance party."""
        moves = ["Cha-cha-cha!", "Time to boogie!", "Let's breakdance!"]
        await send_character(ctx, "bloom", self.responses.choose('dance', moves) + " 💃")

    @commands.command()
    async def sunshine(self, ctx):
        """Shower the chat with sunshine."""
        quotes = [
            "Sunshine, lollipops, and rainbows!",
            "You're my little ray of light!",
            "Let's chase the clouds away!",
        ]
        await send_character(ctx, "bloom", self.responses.choose('sunshine', quotes))

    @commands.command()
    async def flower(self, ctx):
        """Share a virtual flower."""
        flowers = ["🌸", "🌺", "🌷", "🌻", "💮"]
        await send_character(ctx, "bloom", self.responses.choose('flower', flowers) + " for you!")

    @commands.command()
    async def comfort(self, ctx):
        """Offer supportive words."""
        await send_character(ctx, "bloom", self.responses.choose('comfort', self.comfort_lines), 'care')

    @commands.command()
    async def story(self, ctx):
        """Tell a short whimsical story."""
        await send_character(ctx, "bloom", self.responses.choose('story', self.story_lines))

    @commands.command()
    async def goodnight(self, ctx):
        """Say goodnight with flair."""
        await send_character(ctx, "bloom", self.responses.choose('goodnight', self.goodnight_lines), 'sleep')


async def setup(bot: commands.Bot):
    """Load the cog."""
    await bot.add_cog(BloomCog(bot))
