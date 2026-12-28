import random
import asyncio
from discord.ext import commands
import discord
from src.guild_data import GuildData, MAX_CUSTOM_TRIVIA
from src.trivia_questions import CURATED

COG_VERSION = "1.6"
MAX_ROUNDS = 64

NUMBER_WORDS = {
    0: "zero",
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
    13: "thirteen",
    14: "fourteen",
    15: "fifteen",
    16: "sixteen",
    17: "seventeen",
    18: "eighteen",
    19: "nineteen",
    20: "twenty",
    30: "thirty",
    40: "forty",
    50: "fifty",
    60: "sixty",
    70: "seventy",
    80: "eighty",
    90: "ninety",
    100: "one hundred",
}


def number_to_words(n: int) -> str:
    if n in NUMBER_WORDS:
        return NUMBER_WORDS[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        word = NUMBER_WORDS[tens * 10]
        if ones:
            word += "-" + NUMBER_WORDS[ones]
        return word
    return str(n)


class TriviaCog(commands.Cog):
    """Offline math, curated categories and private server-specific trivia."""

    def __init__(self, bot: commands.Bot, data=None, rng=None):
        self.bot = bot
        self.data = data if data is not None else GuildData()
        self.rng = rng if rng is not None else random
        self.questions = self._generate_questions(500)
        self.categories = {"math": self.questions}
        self.categories.update({name: [{"question": question, "answers": answers} for question, answers in rows]
                                for name, rows in CURATED.items()})
        self.rounds = set()

    def _generate_questions(self, count: int):
        questions = []
        operations = ["+", "-", "*"]
        for _ in range(count):
            op = self.rng.choice(operations)
            if op == "+":
                a = self.rng.randint(1, 100)
                b = self.rng.randint(1, 100)
                question = f"What is {a} + {b}?"
                ans = a + b
            elif op == "-":
                a = self.rng.randint(1, 100)
                b = self.rng.randint(0, a)
                question = f"What is {a} - {b}?"
                ans = a - b
            else:
                a = self.rng.randint(1, 12)
                b = self.rng.randint(1, 12)
                question = f"What is {a} * {b}?"
                ans = a * b
            questions.append(
                {"question": question, "answers": [str(ans), number_to_words(ans)]}
            )
        return questions

    @commands.command()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def trivia(self, ctx, category: str = "random"):
        """Play offline trivia: random, math, science, gaming, general, squad, custom or categories."""
        category = category.casefold()
        if category in {"categories", "help", "list"}:
            await ctx.send("Trivia categories: random, math, science, gaming, general, squad, custom (server-specific). "
                           "Use !trivia <category> to play.")
            return
        if category not in {*self.categories, "random", "custom"}:
            await ctx.send("Unknown trivia category. Try !trivia categories.")
            return
        guild = getattr(ctx, "guild", None)
        scope = (getattr(guild, "id", None), ctx.channel.id)
        if scope in self.rounds or len(self.rounds) >= MAX_ROUNDS:
            await ctx.send("A trivia round is already active here, or the trivia room is busy. Try again shortly.")
            return
        self.rounds.add(scope)
        try:
            pools = dict(self.categories)
            if category in {"random", "custom"} and guild:
                custom = await asyncio.to_thread(self.data.trivia_questions, guild.id)
                if custom:
                    pools["custom"] = custom
            if category == "random":
                # Select the category first, so the large math pool doesn't drown out curated questions.
                category = self.rng.choice(tuple(pools))
            if category not in pools:
                await ctx.send("No custom trivia questions are available in this server.")
                return
            qa = self.rng.choice(pools[category])
            await ctx.send(f"**{category.title()} trivia** — {qa['question']} (15 seconds)",
                           allowed_mentions=discord.AllowedMentions.none())

            def check(m):
                return (m.channel == ctx.channel and m.author == ctx.author
                        and not m.content.startswith(("!", "*", "?", "~")))

            try:
                msg = await self.bot.wait_for("message", timeout=15.0, check=check)
            except asyncio.TimeoutError:
                await ctx.send(f"Time's up! The answer was **{qa['answers'][0]}**.",
                               allowed_mentions=discord.AllowedMentions.none())
            else:
                normalize = lambda text: " ".join(text.casefold().split())  # noqa: E731
                if any(normalize(msg.content) == normalize(ans) for ans in qa["answers"]):
                    await ctx.send("Correct!")
                else:
                    await ctx.send(f"Nope! The answer was **{qa['answers'][0]}**.",
                                   allowed_mentions=discord.AllowedMentions.none())
        finally:
            self.rounds.discard(scope)

    @commands.command(name="addtrivia")
    @commands.is_owner()
    @commands.guild_only()
    async def add_trivia(self, ctx, *, qa: str):
        """Add a new trivia question. Use `question | ans1 ; ans2` format."""
        if "|" not in qa:
            await ctx.send("Format should be: question | answer1 ; answer2")
            return
        question, answers = [part.strip() for part in qa.split("|", 1)]
        answer_list = [a.strip().lower() for a in answers.split(";") if a.strip()]
        if not question or len(question) > 1000 or not 1 <= len(answer_list) <= 8 or any(len(a) > 200 for a in answer_list):
            await ctx.send("Enter a question up to 1000 characters and 1–8 answers up to 200 characters each.")
            return
        if not getattr(ctx, "guild", None):
            await ctx.send("Add custom trivia in a server, not in DMs.")
            return
        saved = await asyncio.to_thread(self.data.save_trivia, ctx.guild.id, question, answer_list)
        if not saved:
            await ctx.send(f"This server reached its {MAX_CUSTOM_TRIVIA}-question cap. Existing questions can still be updated.")
            return
        await ctx.send("Trivia question saved for this server.")


async def setup(bot: commands.Bot):
    await bot.add_cog(TriviaCog(bot))
