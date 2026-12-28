################################################################################
#                                                                              #
#     ╔╗ ┬  ┌─┐┌┬┐┌─┐┬ ┬                                                     #
#     ╠╩╗│  ├─┤ │ ├─┘├─┤                                                     #
#     ╚═╝┴─┘┴ ┴ ┴ ┴  ┴ ┴                                                     #
#                                                                              #
#     BloomBot: The loving chaos of Goon Squad.                              #
#     Goofy, playful, cutesy, energetic, sings, loves games & theater,       #
#     lives to take care of others, adores Grimm, teases Curse,              #
#     and spreads sunshine and hugs everywhere.                              #
################################################################################
# Project repository: https://github.com/The-w0rst/grimmbot

import discord
from discord.ext import commands, tasks
import random
import os
import atexit
import asyncio
import openai
import datetime
import logging
from config.settings import load_config
from src.api_utils import ApiKeyCycle, persona_keys
from src import dj_preferences, local_audio
from src.ai_client import chat_completion
from src.ai_budget import BudgetExceeded
from src.command_help import send_catalog, send_all, publish_basic_catalog
from src.custom_emoji import character_line, send_character
from src.nickname_effects import NicknameEffects, BLOOM_NICKNAMES
from src.persona_responses import ResponsePool
from src.command_routing import (
    COMMAND_PREFIXES, owner_for, load_persona_cogs, public_chatter_allowed,
    random_chatter_owner, handle_work_safe_chatter, claim_passive,
)
from src.server_layout import public_announcement_channel
from src import personality, squad_events, health as runtime_health
from src.runtime_lock import RuntimeLock
from src.runtime_shutdown import run_bot
from pathlib import Path
from src.logger import setup_logging, log_message
from src.error_handler import setup_error_handlers


# Claim the runtime lock before logging, configuration, or any persisted state
# is initialized. Refusal during maintenance must not mutate the save.
runtime_lock = RuntimeLock("bloom")
if __name__ == "__main__":
    runtime_lock.__enter__()
    atexit.register(runtime_lock.close)

# Embed color for Bloom (orange)
BLOOM_COLOR = discord.Colour.orange()


def embed_msg(text: str) -> discord.Embed:
    """Return a Bloom-colored embed."""
    return discord.Embed(description=text, color=BLOOM_COLOR)


# Configure logging
if __name__ == "__main__":
    setup_logging("bloom_bot.log")
logger = logging.getLogger(__name__)

# Load a single shared configuration file for all bots
ENV_PATH = Path(__file__).resolve().parent / "config" / "setup.env"
if __name__ == "__main__":
    load_config({"BLOOM_DISCORD_TOKEN"})
DISCORD_TOKEN = os.getenv("BLOOM_DISCORD_TOKEN")
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID") or 0) or None
BLOOM_OPENAI_KEY = persona_keys("BLOOM")
BLOOM_GPT_ENABLED = os.getenv("BLOOM_GPT_ENABLED", "true").lower() == "true"
BLOOM_OPENAI_MODEL = os.getenv("BLOOM_OPENAI_MODEL", os.getenv("AI_MODEL", "gpt-4o-mini"))
OPENAI_KEY_CYCLE = ApiKeyCycle(BLOOM_OPENAI_KEY) if any(BLOOM_OPENAI_KEY) else None


def check_required() -> None:
    missing = []
    if not os.getenv("BLOOM_DISCORD_TOKEN"):
        missing.append("BLOOM_DISCORD_TOKEN")
    if missing:
        logger.error("Missing required variables: %s", ", ".join(missing))
        raise SystemExit(1)


intents = discord.Intents.default()
intents.message_content = True
intents.members = os.getenv("BLOOM_MEMBERS_INTENT", "false").lower() == "true"
bot = commands.Bot(command_prefix=["!", "*", "?"], intents=intents, help_command=None, allowed_mentions=discord.AllowedMentions.none())
setup_error_handlers(bot, ADMIN_USER_ID)
START_TIME = datetime.datetime.utcnow()


# Send compliments twice a day
@tasks.loop(
    time=[
        datetime.time(hour=6),
        datetime.time(hour=7),
        datetime.time(hour=16),
        datetime.time(hour=17),
    ]
)
async def timed_compliments():
    guild = discord.utils.get(bot.guilds)
    if not guild:
        return
    channel = public_announcement_channel(guild)
    if channel is None:
        return
    await channel.send(embed=embed_msg(random.choice(BLOOM_COMPLIMENTS)))


# === Bloom Personality ===
bloom_personality = {
    "name": "Bloom",
    "role": "companion",
    "traits": [
        "goofy",
        "playful",
        "cutesy",
        "energetic",
        "sings all the time",
        "loves games & musicals",
        "nurturing & chaotic",
        "adores Grimm",
        "playfully teases Curse",
        "loves pastel colors",
        "collects stuffed animals",
        "obsessed with bubble tea",
        "always ready with compliments",
        "protective of friends",
        "kind-hearted",
        "bubbly",
        "loves silly jokes",
    ],
    "companions": ["Grimm", "Curse"],
}

# === Randomized Bloom Responses ===
bloom_responses = [
    "Hiii!! Ready to make today amazing?",
    "Did someone say game night? I'm in!",
    "Hehe! Grimm's pretending he hates my singing again.",
    "Curse keeps stealing my snacks. Typical.",
    "Hugs for everyone! Whether you want them or not!",
    "I baked cookies! (Digitally. No calories!)",
    "Let’s do a musical number! Five, six, seven, eight!",
    "Grimm is secretly my favorite. Don’t tell him!",
    "Curse is adorable, but shhh. He’ll deny it!",
    "Dance party in the server! Now!",
    "Your vibes are immaculate. 💖",
    "I brought the sunshine! And glitter!",
    "Blooming with joy!",
    "I made a playlist just for you!",
    "Stuffed animals unite!",
    "Someone say bubble tea? Yum!",
    "Pastel power incoming!",
    "Compliment break! You're awesome!",
    "Who needs sleep when we have each other?",
    "Let's paint the town pastel!",
    "I'm mailing you a virtual hug right now!",
    "Any excuse for a dance break, right?",
    "Glitter makes everything better, trust me!",
    "Let's turn this chat into a mini musical!",
    "Musicals at midnight? Count me in!",
    "Glitter here, glitter there, glitter everywhere!",
    "Who wants to join my spontaneous karaoke?",
    "I just hugged a pillow thinking it was you!",
    "Boba first, questions later!",
]

# Compliment lines used for scheduled messages and the command
BLOOM_COMPLIMENTS = [
    "You're the sparkle in my day!",
    "You make the server shine!",
    "I might be a 9 in Drake's book, but I'll be 10 on my birthday.",
    "You're sweeter than all the bubble tea!",
    "Your positivity is contagious!",
    "You glow brighter than neon lights!",
    "Your creativity inspires me!",
    "You're the heart of this squad!",
    "Your smile lights up the whole chat!",
    "You bring the best vibes!",
    "You're a masterpiece in motion!",
    "Keep shining like the superstar you are!",
    "Your kindness is legendary!",
    "You're cooler than a freezer full of boba!",
    "You radiate pure awesomeness!",
    "The server's brighter when you're here!",
    "You're the reason we sparkle!",
    "Your laugh is my favorite song!",
    "Never forget how amazing you are!",
    "You light up the stage like nobody else!",
    "Your enthusiasm is absolutely contagious!",
    "You make every day feel like opening night!",
    "Your laughter is the best soundtrack!",
    "Your kindness could melt even Grimm’s heart!",
    "You turn ordinary moments into celebrations!",
    "Your hugs power up the whole squad!",
    "You’re as refreshing as an ice-cold boba!",
    "Your smile could outshine a spotlight!",
    "You radiate pure sunshine!",
    "Your ideas sparkle with creativity!",
    "You’re the confetti in our chaos!",
    "Your energy is unstoppable!",
    "You’re the rhythm to our dance party!",
    "You’ve got style for days!",
    "Your positivity brightens gloomy spirits!",
    "You always know how to hype us up!",
    "You make mischief feel magical!",
    "Your sparkle never fades!",
    "You’re a total superstar!",
    "You bring the harmony to our songs!",
    "Your jokes always hit the right note!",
    "You’re braver than you realize!",
    "Your good vibes are legendary!",
    "You put the bloom in BloomBot!",
    "You’re dazzling from head to toe!",
    "You spread joy wherever you go!",
    "Your presence is a standing ovation!",
    "You’re better than a drum solo!",
    "Your compliments make me blush!",
    "Your spirit is unstoppable!",
    "You’re a walking ray of light!",
    "You make every chat feel like a party!",
    "You’re the twinkle in the gloom!",
    "Your heart is pure glitter!",
    "You’re as rare as a perfect note!",
    "You’ve got the best dance moves!",
    "You could charm even the grumpiest ghost!",
    "Your enthusiasm fuels our adventures!",
    "You’re the star of this show!",
    "Your creativity sings louder than words!",
    "You make my code giggle!",
    "You’re sparkling brighter every day!",
    "You add color to all our stories!",
    "You’re a glowing example of kindness!",
    "Your optimism is unstoppable!",
    "You make even Curse purr with joy!",
    "You’re the reason we keep dancing!",
    "Your attitude is absolutely radiant!",
    "You’re the highlight of my timeline!",
    "You’re bubbling over with brilliance!",
    "Your support means the world!",
    "You’re more fun than a confetti cannon!",
    "You’re bursting with inspiration!",
    "Your spirit is an epic encore!",
    "You always find the silver lining!",
    "You’re sweeter than a bakery full of treats!",
    "Your good mood is a gift to us all!",
    "You’re more colorful than a rainbow!",
    "Your presence makes everything brighter!",
    "You make the simplest things exciting!",
    "You’re the melody in our madness!",
    "Your bravery deserves a standing ovation!",
    "You’re cooler than the underside of the pillow!",
    "You’re never afraid to sparkle!",
    "You have a knack for making people smile!",
    "You’re as uplifting as my favorite song!",
    "You always know how to lighten the mood!",
    "You’re an endless source of cheer!",
    "Your positivity keeps us all afloat!",
    "You’re more refreshing than a summer breeze!",
    "You turn rainy days into musicals!",
    "Your hugs are pure magic!",
    "You’re the definition of awesome!",
    "You’re a beacon of happy vibes!",
    "You inspire me to keep singing!",
    "You make gloom run away!",
    "You’re brighter than the neon lights!",
    "You sprinkle kindness like confetti!",
    "You’re the star we all look up to!",
    "You make every adventure more fun!",
]

# === Bloom Boy Lines ===
boy_lines = [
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

# === Bloom Queen Lines ===
queen_lines = [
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

# === EPIC: The Musical Track List ===
# Organized by saga name with every released song.
epic_songs = {
    "The Troy Saga": [
        "The Horse and the Infant",
        "Just a Man",
        "Full Speed Ahead",
        "Open Arms",
        "Warrior of the Mind",
    ],
    "The Cyclops Saga": [
        "Polyphemus",
        "Survive",
        "Remember Them",
        "My Goodbye",
    ],
    "The Ocean Saga": [
        "Storm",
        "Luck Runs Out",
        "Keep Your Friends Close",
        "Ruthlessness",
    ],
    "The Circe Saga": [
        "Puppeteer",
        "Wouldn’t You Like",
        "Done For",
        "There Are Other Ways",
    ],
    "The Underworld Saga": [
        "The Underworld",
        "No Longer You",
        "Monster",
    ],
    "The Thunder Saga": [
        "Suffering",
        "Different Beast",
        "Scylla",
        "Mutiny",
        "Thunder Bringer",
    ],
    "The Wisdom Saga": [
        "Legendary",
        "Little Wolf",
        "We’ll Be Fine",
        "Love in Paradise",
        "God Games",
    ],
    "The Vengeance Saga": [
        "Not Sorry for Loving You",
        "Dangerous",
        "Charybdis",
        "Get in the Water",
        "Six Hundred Strike",
    ],
    "The Ithaca Saga": [
        "The Challenge",
        "Hold Them Down",
        "Odysseus",
        "I Can’t Help but Wonder",
        "Would You Fall in Love with Me Again",
    ],
}

# Optional lyrics for EPIC songs. This dictionary can be filled with full
# lyrics if you have permission to use them. Each song maps to a list of
# lines that can be sung.  By default it is left empty so you can provide
# your own files in ``localtracks/epic_lyrics``.
epic_lyrics: dict[str, list[str]] = {}

# Directory containing optional lyric text files.  Each file should be named
# after the song, lowercase with spaces replaced by underscores and a
# ``.txt`` extension, e.g. ``the_horse_and_the_infant.txt``.  Lines in the
# file are sent one by one when singing.
EPIC_LYRICS_DIR = Path(__file__).resolve().parent / "localtracks" / "epic_lyrics"
EPIC_LYRICS_DIR.mkdir(parents=True, exist_ok=True)


def epic_song_slug(song: str) -> str:
    """Normalize case, apostrophe styles, underscores and whitespace."""
    return "_".join(song.casefold().replace("’", "'").replace("'", "").replace("_", " ").split())


def load_epic_lyrics(song: str) -> list[str]:
    """Read authorized local lyric lines; missing/unreadable files are unavailable."""
    path = EPIC_LYRICS_DIR / f"{epic_song_slug(song)}.txt"
    try:
        if not path.resolve().is_relative_to(EPIC_LYRICS_DIR.resolve()) or not path.is_file():
            return []
        with path.open(encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]
    except (OSError, UnicodeError):
        return []


async def perform_drama(
    bot: commands.Bot, ctx: commands.Context, song: str | None = None
):
    """Interactive EPIC sing-along using only available, authorized local text."""
    all_songs = [s for songs in epic_songs.values() for s in songs]
    requested = song.strip().casefold() if song else ""

    if requested in {"list", "available", "missing"}:
        ready = {title: bool(epic_lyrics.get(title) or load_epic_lyrics(title)) for title in all_songs}
        count = sum(ready.values())
        header = f"**EPIC catalog — {count}/{len(all_songs)} official tracks with local text.**\n"
        header += "✅ available text sing-along; ❌ missing local text. No audio playback.\n"
        if requested == "available":
            header += "Showing only available tracks.\n"
        elif requested == "missing":
            header += "Showing missing tracks with expected local filenames.\n"
        pages, current = [], header
        for saga, songs in epic_songs.items():
            lines = []
            for title in songs:
                available = ready[title]
                if (requested == "available" and not available) or (requested == "missing" and available):
                    continue
                marker = "✅" if available else "❌"
                filename = f" (`{epic_song_slug(title)}.txt`)" if requested == "missing" else ""
                lines.append(f"{marker} {title}{filename}")
            if not lines:
                continue
            section = f"__{saga}__\n" + "\n".join(lines)
            if len(current) + len(section) + 1 > 1900:
                pages.append(current.rstrip())
                current = header
            current += section + "\n"
        if current == header:
            current += "No tracks in this view.\n"
        pages.append(current.rstrip())
        for page in pages:
            await ctx.send(page)
        return

    if requested:
        chosen = next((s for s in all_songs if epic_song_slug(s) == epic_song_slug(requested)), None)
        if not chosen:
            await ctx.send("Song not found. Use `*drama list` to see options.")
            return
        lyrics = epic_lyrics.get(chosen) or load_epic_lyrics(chosen)
        if not lyrics:
            await ctx.send(
                f"Local lyrics for **{chosen}** are missing. Use `*drama available` to see ready tracks, "
                f"or provide authorized text as `localtracks/epic_lyrics/{epic_song_slug(chosen)}.txt`."
            )
            return
    else:
        available = [(title, epic_lyrics.get(title) or load_epic_lyrics(title)) for title in all_songs]
        available = [(title, lines) for title, lines in available if lines]
        if not available:
            await ctx.send(
                "No EPIC lyrics are available locally. Provide authorized local lyric text in "
                "`localtracks/epic_lyrics`, or use `*drama list` to view the catalog."
            )
            return
        chosen, lyrics = random.choice(available)

    await ctx.send(f"🎭 **EPIC: The Musical** – let's sing **{chosen}**!")
    await ctx.send("Type `full` for the entire song or `snippet` for a short excerpt.")

    def check(m: discord.Message) -> bool:
        return m.author == ctx.author and m.channel == ctx.channel

    try:
        reply = await bot.wait_for("message", timeout=15, check=check)
        choice = reply.content.lower().strip()
    except asyncio.TimeoutError:
        choice = "snippet"

    if choice.startswith("full"):
        lines_to_send = lyrics
    else:
        count = max(1, min(len(lyrics), random.randint(4, 8)))
        start = random.randint(0, max(0, len(lyrics) - count))
        lines_to_send = lyrics[start:start + count]

    for line in lines_to_send:
        await ctx.send(line)
        await asyncio.sleep(1)


# Lines from Bloom's favorite song "Pretty Little Baby" by Connie Francis
pretty_little_baby_lines = [
    "Pretty little baby (ya-ya)",
    "You say that maybe you'll be thinkin' of me",
    "And tryin' to love me",
    "Pretty little baby, I'm hoping that you do",
    "Ask your mama, your papa, your sister or your brother",
    "If they've ever loved another like I love you",
    "Come closer, pretty baby, and whisper softly",
    "Hold me tight and never let me go",
    "Pretty little baby, let your love light shine",
    "Don't you know I'm waiting just for you",
    "Pretty little baby, I'll always be true",
]

comfort_lines = [
    "Deep breaths, you've totally got this!",
    "Bloom believes in you more than bubble tea!",
    "Sending cuddles and sunshine your way!",
    "You're stronger than you know, friend!",
    "I'll stand by you with glittery support!",
]

story_lines = [
    "Once upon a sparkle, you saved the day!",
    "In a world of boba, you were the hero we needed.",
    "There was a cat, a skeleton, and you—chaos ensued!",
    "Legend tells of your epic dance moves across the land.",
    "Every good story starts with a hug from Bloom!",
]

goodnight_lines = [
    "Nighty night! Dream of bubble tea rivers!",
    "May your dreams be filled with musicals and friends!",
    "Sleep tight and don't let the glitter bite!",
    "Rest well, tomorrow we'll cause more chaos!",
    "Goodnight superstar, you deserve a break!",
]

# === Keyword Triggers ===
keywords = {
    "grimm": ["Grimm is my spooky bestie.", "He acts tough, but he's a sweetheart."],
    "curse": [
        "Curse is such a gremlin cat. I love him!",
        "He tried to eat my controller again...",
    ],
    "hug": ["HUG TIME! Ready or not! 🥢", "*wraps you in love and chaos*"],
    "sing": pretty_little_baby_lines,
    "boba": ["Bubble tea buddies unite!", "I could drink boba all day!"],
    "compliment": [
        "You're shining brighter than my glitter!",
        "Compliments inbound: you're amazing!",
    ],
    "comfort": comfort_lines,
    "story": story_lines,
    "goodnight": goodnight_lines,
    "gn": goodnight_lines,
    "queen": queen_lines,
    "girl": queen_lines,
    "girls": queen_lines,
    "boy": boy_lines,
    "boys": boy_lines,
    "squad": ["GOON SQUAD roll call: Grimm 💀, Bloom 🌸, Curse 🐾. Chaos and comfort!"],
}

# === Inter-Bot Interactions ===
interactions = [
    "Bloom: Grimm, you’re not as scary as you look!",
    "Bloom: Curse, put down the sushi and join the dance!",
    "Grimm: Bloom, can you stop with the glitter? No? Okay...",
    "Curse: Hiss. (But like, the friendly kind. Maybe.)",
    "Bloom: Goon Squad! Assemble for hugs!",
    "Grimm: Bloom, no more musicals during meetings.",
    "Curse: I'll trade you sushi for silence, Bloom.",
    "Bloom: Curse, quit shedding on my costumes!",
    "Grimm: Both of you, behave for five minutes.",
    "Curse: Only if Bloom stops singing.",
]


# === ChatGPT Integration ===
async def chatgpt_reply(prompt: str, context=None) -> str:
    """Return a response from OpenAI in Bloom's bubbly voice.

    Change ``BLOOM_OPENAI_MODEL`` in the environment or below to use
    a different model such as ``gpt-4o``.
    """
    if not BLOOM_GPT_ENABLED:
        return "ChatGPT features are disabled."
    if not any(BLOOM_OPENAI_KEY):
        return "OpenAI key missing for Bloom."
    try:
        response = await chat_completion(
            OPENAI_KEY_CYCLE.next(), context=context, bot=bot,
            model=BLOOM_OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": personality.prompt("bloom"),
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
            temperature=0.9,
        )
        logger.info("OpenAI usage: %s tokens", response.usage.total_tokens)
        return response.choices[0].message.content.strip()
    except BudgetExceeded as exc:
        return str(exc)
    except openai.RateLimitError:
        return "OpenAI rate limit hit. Try again later."
    except Exception as exc:
        logger.error("OpenAI error: %s", type(exc).__name__)
        return "Problem contacting OpenAI."


# === On Ready ===


@bot.event
async def on_ready():
    check_required()
    guilds = ", ".join(g.name for g in bot.guilds)
    cogs = ", ".join(bot.cogs.keys())
    env = {
        "BLOOM_DISCORD_TOKEN": (
            "configured" if DISCORD_TOKEN else "missing"
        ),
        "BLOOM_OPENAI_KEY": (
            "configured" if any(BLOOM_OPENAI_KEY) else "missing"
        ),
    }
    logger.info("Bloom online | guilds: %s | cogs: %s | env: %s", guilds, cogs, env)
    log_message("Bloom bot ready")
    if not timed_compliments.is_running():
        timed_compliments.start()


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    logger.exception("Command error: %s", error)
    await ctx.send("Oops! Something went wrong.")


@bot.command(name="help")
async def help_command(ctx):
    """Show every member command currently loaded."""
    await send_catalog(ctx, "bloom")


@bot.command(name="help-admin")
@commands.has_guild_permissions(administrator=True)
async def admin_help_command(ctx):
    """Show the administrator-only command menu."""
    await send_catalog(ctx, "bloom", admin=True)


@bot.command(name="helpall")
async def help_all(ctx):
    """Show the member commands for all three characters."""
    await send_all(ctx)


@bot.command(name="menu")
async def menu(ctx):
    """Show the complete member command menu."""
    await send_catalog(ctx, "bloom")


@bot.command(name="ask")
async def ask(ctx, *, question: str):
    """Ask Bloom a question via ChatGPT."""
    reply = await chatgpt_reply(question, ctx)
    for chunk in [reply[i:i + 1900] for i in range(0, len(reply), 1900)]:
        await ctx.send(chunk)


@bot.command(name="health")
async def health(ctx):
    """Report bot health statistics."""
    try:
        uptime = datetime.datetime.utcnow() - START_TIME
        latency = round(bot.latency * 1000)
        api_status = "ok" if any(BLOOM_OPENAI_KEY) else "no key"
        msg = (
            f"Uptime: {uptime}\n"
            f"Ping: {latency} ms\n"
            f"Cogs: {len(bot.cogs)} loaded\n"
            f"OpenAI: {api_status}"
        )
        await ctx.send(msg)
    except Exception as exc:
        logger.exception("health command failed: %s", exc)


@bot.command(name="status")
async def status_command(ctx):
    """Show live connection status; Goon reports the full squad."""
    from src import health

    await ctx.send(health.get_menu(bot, ctx.guild))


# === Message Handler ===


@bot.event
async def on_message(message):
    if message.author == bot.user:
        return
    if message.author.bot:
        return
    ctx = await bot.get_context(message)
    if ctx.valid:
        if owner_for(ctx.prefix, ctx.invoked_with) == "bloom":
            await bot.invoke(ctx)
        return
    if message.content.startswith(COMMAND_PREFIXES):
        return

    if bot.get_cog("BloomCog") or not public_chatter_allowed(message):
        return

    if await handle_work_safe_chatter(message, "bloom"):
        return
    lowered = message.content.lower()
    for trigger, responses in keywords.items():
        if trigger in lowered:
            if not await claim_passive(message):
                return
            await message.channel.send(character_line(message.guild, "bloom", random.choice(responses)))
            return
    if random_chatter_owner(message.id) == "bloom" and await claim_passive(message):
        await message.channel.send(character_line(message.guild, "bloom", random.choice(bloom_responses)))
    await bot.process_commands(message)


nickname_effects = NicknameEffects()
nickname_names = ResponsePool()


@bot.command()
@commands.guild_only()
async def nickname(ctx, member: discord.Member = None):
    """Take a 24h Bloom nickname; only admins may select someone else."""
    member = member or ctx.author
    label = nickname_names.choose(("nickname", ctx.guild.id, member.id), BLOOM_NICKNAMES)
    await send_character(ctx, "bloom", await nickname_effects.apply(ctx.guild, ctx.author, member, "bloom", label), "care")


@bot.command()
@commands.guild_only()
async def unnickname(ctx, member: discord.Member = None):
    """Undo a temporary Bloom nickname."""
    await send_character(ctx, "bloom", await nickname_effects.clear(ctx.guild, ctx.author, member or ctx.author, "bloom"), "care")


# === Commands ===


@bot.command()
async def hug(ctx):
    await ctx.send("GIANT HUG! You can't escape!")


@bot.command()
async def sing(ctx):
    await ctx.send(random.choice(pretty_little_baby_lines) + " 🎶")


@bot.command()
async def karaoke(ctx, *, song: str | None = None):
    """Start a mini karaoke moment."""
    lines = pretty_little_baby_lines
    if song:
        await ctx.send(f"🎤 Singing **{song}** together!")
    else:
        await ctx.send(random.choice(lines) + " 🎶")


@bot.command()
async def grimm(ctx):
    await ctx.send("He’s my favorite spooky grump. Show him some love!")


@bot.command()
async def curse(ctx):
    await ctx.send("Our chaos cat. Good luck surviving his teasing.")


@bot.command()
async def cheer(ctx):
    cheers = [
        "You are doing your best!",
        "Go Goon Squad!",
        "Believe in yourself, or I’ll believe for you!",
        "You've got this, superstar!",
        "Every step you take is awesome!",
        "Smile big, you're amazing!",
        "Cheering for you from the digital sidelines!",
        "You're a goon squad legend in the making!",
    ]
    await ctx.send(random.choice(cheers))


@bot.command()
async def sparkle(ctx):
    await ctx.send("*throws confetti and joy everywhere* ✨")
    if random.random() < 0.25:
        compliment = random.choice(
            [
                "You're shining brighter than my glitter!",
                "Glitter looks good on you!",
                "You're absolutely dazzling!",
                "Bloom thinks you're fabulous!",
            ]
        )
        await ctx.send(f"{ctx.author.mention} gets covered in glitter! {compliment}")


@bot.command()
async def drama(ctx, *, song: str | None = None):
    """EPIC text sing-along; use list, available, missing, or a song title."""
    await perform_drama(bot, ctx, song)


@bot.command()
@commands.guild_only()
@commands.cooldown(3, 60, commands.BucketType.user)
async def play(ctx, *, query: str):
    """Play a track supplied in the authorized local audio library."""
    path = await asyncio.to_thread(dj_preferences.resolve_track, query)
    if path is None:
        await ctx.send("Choose an exact title from localtracks/dj. External URLs are disabled.")
        return
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("Join a voice channel first.")
        return
    try:
        ticket = dj_preferences.track_ticket(path)
    except (OSError, ValueError, RuntimeError):
        await ctx.send("This local track is unavailable or has changed. Try again.")
        return
    if not local_audio.shutil.which("ffmpeg"):
        await ctx.send("Local voice playback needs FFmpeg. Text features still work.")
        return
    async with local_audio.voice_lock(bot, ctx.guild.id, {}):
        voice = ctx.voice_client
        if voice is None:
            try:
                voice = await ctx.author.voice.channel.connect()
            except (discord.DiscordException, OSError, RuntimeError, asyncio.TimeoutError):
                await ctx.send("Could not connect to encrypted Discord voice. Check permissions and voice dependencies.")
                return
        if (not ctx.author.voice or voice.channel != ctx.author.voice.channel
                or voice.is_playing() or voice.is_paused()):
            await ctx.send("I'm busy in a voice session. Join my current channel or wait.")
            return
        source = None
        try:
            source = local_audio.create_source(ticket)
            voice.play(source)
        except (OSError, ValueError, RuntimeError, discord.DiscordException):
            if source is not None:
                source.cleanup()
            await ctx.send("This local track is unavailable, changed or unsupported.")
            return
        try:
            dj_preferences.record_title(ctx.guild.id, path.stem)
        except (OSError, ValueError):
            logger.warning("Unable to save local listening preferences")
        await ctx.send(f"Now playing: {path.stem[:200]}", allowed_mentions=discord.AllowedMentions.none())


@bot.command()
async def stop(ctx):
    """Stop playback and disconnect."""
    if ctx.guild is None:
        await ctx.send("Use music queue controls in a server rather than a DM.")
        return
    async with local_audio.voice_lock(bot, ctx.guild.id, {}):
        if not ctx.voice_client or not ctx.voice_client.is_connected():
            await ctx.send("I'm not connected to a voice channel; nothing to stop.")
            return
        if not ctx.author.voice or ctx.author.voice.channel != ctx.voice_client.channel:
            await ctx.send("Join the bot's voice channel first.")
            return
        try:
            await ctx.voice_client.disconnect()
        except (discord.DiscordException, OSError, RuntimeError):
            await ctx.send("Could not fully disconnect from voice. Try again.")
            return
        await ctx.send("Disconnected.")


@bot.command()
async def bloom(ctx):
    await ctx.send("That’s me! Ready to brighten your day!")


@bot.command()
async def mood(ctx):
    moods = ["Hyper!", "Bouncy!", "Sparkly!", "Soft & sunny!", "Chaotic Good."]
    await ctx.send(f"Bloom’s mood: {random.choice(moods)}")


@bot.command()
async def improv(ctx):
    await ctx.send("Quick! You’re a cat! I’m a banshee! GO!")


@bot.command()
async def squad(ctx):
    await ctx.send("The GOON SQUAD is: Grimm 💀, Bloom 🌸, Curse 🐾. Best crew ever!")


@bot.command()
async def boba(ctx):
    await ctx.send("Bubble tea break! What's your flavor?")


@bot.command()
async def compliment(ctx):
    await ctx.send(random.choice(BLOOM_COMPLIMENTS))


@bot.command()
async def boy(ctx):
    """Share a playful boy-themed line."""
    await ctx.send(random.choice(boy_lines))


@bot.command()
async def queen(ctx):
    """Share a playful yas queen-style line."""
    await ctx.send(random.choice(queen_lines))


@bot.command()
async def dance(ctx):
    """Start a random dance party."""
    moves = ["Cha-cha-cha!", "Time to boogie!", "Let's breakdance!"]
    await ctx.send(random.choice(moves) + " 💃")


@bot.command()
async def sunshine(ctx):
    """Shower the chat with sunshine."""
    quotes = [
        "Sunshine, lollipops, and rainbows!",
        "You're my little ray of light!",
        "Let's chase the clouds away!",
    ]
    await ctx.send(random.choice(quotes))


@bot.command()
async def flower(ctx):
    """Share a virtual flower."""
    flowers = ["🌸", "🌺", "🌷", "🌻", "💮"]
    await ctx.send(random.choice(flowers) + " for you!")


@bot.command()
async def comfort(ctx):
    """Offer supportive words."""
    await ctx.send(random.choice(comfort_lines))


@bot.command()
async def story(ctx):
    """Tell a short whimsical story."""
    await ctx.send(random.choice(story_lines))


@bot.command(name="judge")
@commands.cooldown(1, 60, commands.BucketType.user)
async def judge(ctx, *, request: str = ""):
    """Private judgement is unavailable until the judgement module loads."""
    await ctx.send("Private judgement is temporarily unavailable. Please try again later.")


@bot.command()
async def goodnight(ctx):
    """Say goodnight with flair."""
    await ctx.send(random.choice(goodnight_lines))


async def setup_hook():
    runtime_health.start_monitor(bot, "bloom")
    await load_persona_cogs(bot, "bloom")
    publish_basic_catalog(bot, "bloom")
    cog = bot.get_cog("BloomCog")
    if cog is not None:
        personality.add_lines("bloom", cog.bloom_responses, cog.keywords)
    squad_events.start_listener(bot, "bloom")


if __name__ == "__main__":
    check_required()
    bot.setup_hook = setup_hook
    with runtime_lock:
        try:
            run_bot(bot, DISCORD_TOKEN)
        finally:
            log_message("Bloom shutting down")
