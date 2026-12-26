import os
from discord.ext import commands
from src.api_utils import ApiKeyCycle, persona_keys
from src.ai_client import chat_completion
from src.ai_budget import BudgetExceeded

COG_VERSION = "1.5"

# Environment values are read from the parent process
try:
    OPENAI_KEY_CYCLE = ApiKeyCycle(persona_keys("GOON"))
except ValueError:
    OPENAI_KEY_CYCLE = None

SYSTEM_MESSAGES = {
    "Grimm": "You are Grimm, a grumpy but caring skeleton leader. Keep replies short, sarcastic and protective.",
    "Bloom": "You are Bloom, an energetic reaper with a love of musicals and hugs. Speak with lots of enthusiasm and emojis!",
    "Curse": "You are Curse, a mischievous cat. Respond with playful snark and cat-like behavior.",
}


class GPTCog(commands.Cog):
    """Cog that adds a ChatGPT-based chat command and mention replies. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _system_prompt(self) -> str:
        name = self.bot.user.name if self.bot.user else "GoonBot"
        return SYSTEM_MESSAGES.get(
            name, f"You are {name}, a helpful member of the Goon Squad."
        )

    async def _chatgpt(self, prompt: str, context=None) -> str:
        try:
            api_key = OPENAI_KEY_CYCLE.next()
        except Exception:
            return "OpenAI API key not configured."
        try:
            response = await chat_completion(
                api_key, context=context, bot=self.bot,
                model=os.getenv("AI_MODEL", "gpt-4o-mini"),
                messages=[
                    {"role": "system", "content": self._system_prompt()},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=150,
                temperature=0.8,
            )
            return response.choices[0].message.content.strip()
        except BudgetExceeded as exc:
            return str(exc)
        except Exception:
            return "Sorry, I couldn't reach ChatGPT."

    @commands.command(name="chat")
    async def chat(self, ctx, *, prompt: str):
        """Chat with the bot using ChatGPT."""
        reply = await self._chatgpt(prompt, ctx)
        await ctx.send(reply)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or self.bot.user not in message.mentions:
            return
        if message.content.startswith(("!", "*", "?", "~")) or (await self.bot.get_context(message)).valid:
            return
        prompt = message.content.replace(self.bot.user.mention, "").strip()
        if not prompt:
            return
        reply = await self._chatgpt(prompt, message)
        await message.channel.send(reply)


async def setup(bot: commands.Bot):
    await bot.add_cog(GPTCog(bot))
