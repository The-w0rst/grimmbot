import asyncio
import io
from PIL import Image, ImageDraw, ImageFont
import discord
from discord.ext import commands
from src.safe_fetch import fetch

COG_VERSION = "2.0"
CDN_HOSTS = {"cdn.discordapp.com", "media.discordapp.net"}
MAX_PIXELS = 16_000_000


def make_image(url, text=None):
    data = fetch(url, CDN_HOSTS, 8 * 1024 * 1024)
    with Image.open(io.BytesIO(data)) as source:
        if source.width * source.height > MAX_PIXELS:
            raise ValueError("Image dimensions exceed the limit.")
        image = source.convert("RGB")
    if text is None:
        image = Image.eval(image, lambda x: 255 - x)
    else:
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.truetype("arial.ttf", 20)
        except Exception:
            font = ImageFont.load_default()
        draw.text((10, 10), text[:500], fill="white", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


class ImageCog(commands.Cog):
    """Image editing from Discord-hosted attachments only."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command()
    @commands.cooldown(2, 60, commands.BucketType.user)
    async def caption(self, ctx, url: str, *, text: str):
        try:
            buffer = await asyncio.to_thread(make_image, url, text)
            await ctx.send(file=discord.File(buffer, filename="caption.png"))
        except Exception:
            await ctx.send("Upload an image to Discord and provide its attachment URL, within the size limit.")

    @commands.command()
    @commands.cooldown(2, 60, commands.BucketType.user)
    async def invert(self, ctx, url: str):
        try:
            buffer = await asyncio.to_thread(make_image, url)
            await ctx.send(file=discord.File(buffer, filename="invert.png"))
        except Exception:
            await ctx.send("Upload an image to Discord and provide its attachment URL, within the size limit.")


async def setup(bot: commands.Bot):
    await bot.add_cog(ImageCog(bot))
