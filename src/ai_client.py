"""Single text-only OpenAI path with no tool execution and a local budget."""
import asyncio
import logging
import os

import openai

from src import ai_budget

logger = logging.getLogger(__name__)


async def notify_usage(context, bot=None):
    if context is None:
        return
    guild = getattr(context, "guild", None)
    client = bot or getattr(context, "bot", None)
    if client is None:
        return
    try:
        alerts = await asyncio.to_thread(ai_budget.alert_messages, getattr(guild, "id", "dm"))
        for scope, message in alerts:
            owner_id = os.getenv("ADMIN_USER_ID") if scope == "global" else getattr(guild, "owner_id", None)
            if owner_id:
                try:
                    user = await client.fetch_user(int(owner_id))
                    await user.send("Goon Squad usage warning: " + message + " Review API usage if this is unexpected.")
                except Exception:
                    logger.warning("Could not deliver a private AI usage warning.")
    except Exception:
        logger.warning("Could not check AI usage warning thresholds.")


async def chat_completion(api_key, *, messages, model, max_tokens, temperature, context=None, bot=None):
    """No tools, auto-retries, streams, or arbitrary actions; budget first."""
    row, output_cap = await asyncio.to_thread(
        ai_budget.reserve, api_key, messages, max_tokens, context
    )
    client = openai.AsyncOpenAI(api_key=api_key, max_retries=0, timeout=25.0)
    try:
        response = await client.chat.completions.create(
            model=model, messages=messages, max_tokens=output_cap, temperature=temperature,
        )
        usage = getattr(response, "usage", None)
        await asyncio.to_thread(ai_budget.settle, row, getattr(usage, "total_tokens", None))
        return response
    finally:
        # SDK failures still consume the reservation; there is no automatic retry.
        close = getattr(client, "close", None)
        if close:
            try:
                await close()
            except Exception:
                pass
        await notify_usage(context, bot)
