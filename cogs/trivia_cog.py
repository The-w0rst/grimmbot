import random
import asyncio
from discord.ext import commands
import discord
from src.guild_data import GuildData

COG_VERSION = "1.5"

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
    """Randomized trivia game with 500 math questions. Version 1.4."""

    def __init__(self, bot: commands.Bot, data=None):
        self.bot = bot
        self.data = data if data is not None else GuildData()
        self.questions = self._generate_questions(500)
        # add a few fixed general questions
        self.questions.extend(
            [
                {"question": "What is the capital of France?", "answers": ["paris"]},
                {
                    "question": "Who wrote '1984'?",
                    "answers": ["george orwell", "orwell"],
                },
                {
                    "question": "What is the smallest prime number?",
                    "answers": ["2", "two"],
                },
                {
                    "question": "Which planet is known as the Red Planet?",
                    "answers": ["mars"],
                },
            ]
        )

    def _generate_questions(self, count: int):
        questions = []
        operations = ["+", "-", "*"]
        for _ in range(count):
            op = random.choice(operations)
            if op == "+":
                a = random.randint(1, 100)
                b = random.randint(1, 100)
                question = f"What is {a} + {b}?"
                ans = a + b
            elif op == "-":
                a = random.randint(1, 100)
                b = random.randint(0, a)
                question = f"What is {a} - {b}?"
                ans = a - b
            else:
                a = random.randint(1, 12)
                b = random.randint(1, 12)
                question = f"What is {a} * {b}?"
                ans = a * b
            questions.append(
                {"question": question, "answers": [str(ans), number_to_words(ans)]}
            )
        return questions

    @commands.command()
    async def trivia(self, ctx):
        """Ask a random trivia question and wait for an answer."""
        guild = getattr(ctx, "guild", None)
        custom = await asyncio.to_thread(self.data.trivia_questions, guild.id) if guild else []
        qa = random.choice(self.questions + custom)
        await ctx.send(qa["question"], allowed_mentions=discord.AllowedMentions.none())

        def check(m):
            return m.channel == ctx.channel and m.author == ctx.author

        try:
            msg = await self.bot.wait_for("message", timeout=15.0, check=check)
        except asyncio.TimeoutError:
            await ctx.send(f"Time's up! The answer was **{qa['answers'][0]}**.",
                           allowed_mentions=discord.AllowedMentions.none())
        else:
            content = msg.content.lower().strip()
            if any(content == ans for ans in qa["answers"]):
                await ctx.send("Correct!")
            else:
                await ctx.send(f"Nope! The answer was **{qa['answers'][0]}**.",
                               allowed_mentions=discord.AllowedMentions.none())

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
        if not question or len(question) > 1000 or not answer_list or any(len(a) > 200 for a in answer_list):
            await ctx.send("Enter a question up to 1000 characters and answers up to 200 characters each.")
            return
        if not getattr(ctx, "guild", None):
            await ctx.send("Add custom trivia in a server, not in DMs.")
            return
        await asyncio.to_thread(self.data.save_trivia, ctx.guild.id, question, answer_list)
        await ctx.send("Trivia question saved for this server.")


async def setup(bot: commands.Bot):
    await bot.add_cog(TriviaCog(bot))
