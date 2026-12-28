import asyncio
import random
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.trivia_cog import TriviaCog
from src.guild_data import GuildData, MAX_CUSTOM_TRIVIA
from src.trivia_questions import CURATED


def test_curated_trivia_content():
    assert set(CURATED) == {'science', 'gaming', 'general', 'squad'}
    for questions in CURATED.values():
        assert len(questions) >= 20
        assert len({q for q, _ in questions}) == len(questions)
        assert all(q and answers and all(answers) for q, answers in questions)


@pytest.mark.asyncio
async def test_requested_trivia_scoring_and_scope(tmp_path):
    ctx = NS(guild=NS(id=1), author=NS(id=2), channel=NS(id=3), send=AsyncMock())
    data = GuildData(tmp_path / 'data.sqlite3')
    bot = NS(wait_for=AsyncMock())
    cog = TriviaCog(bot, data=data, rng=random.Random(4))
    cog.categories['science'] = [{'question': 'Chemical name?', 'answers': ['sodium chloride']}]

    async def answer(event, *, timeout, check):
        assert timeout == 15
        assert not check(NS(author=NS(id=99), channel=ctx.channel, content='sodium chloride'))
        assert not check(NS(author=ctx.author, channel=ctx.channel, content='?sodium chloride'))
        result = NS(author=ctx.author, channel=ctx.channel, content='SODIUM  chloride')
        assert check(result)
        return result

    bot.wait_for.side_effect = answer
    await cog.trivia.callback(cog, ctx, 'science')
    assert 'Science' in ctx.send.await_args_list[0].args[0]
    assert ctx.send.await_args.args[0] == 'Correct!'
    assert not cog.rounds
    bot.wait_for.side_effect = asyncio.TimeoutError
    await cog.trivia.callback(cog, ctx, 'science')
    assert "Time's up!" in ctx.send.await_args.args[0]
    assert not cog.rounds
    await cog.trivia.callback(cog, ctx, 'categories')
    assert 'science' in ctx.send.await_args.args[0]


def test_custom_trivia_capacity_and_existing_update(tmp_path):
    data = GuildData(tmp_path / 'data.sqlite3')
    for i in range(MAX_CUSTOM_TRIVIA):
        assert data.save_trivia(1, f'Question {i}', ['answer'])
    assert not data.save_trivia(1, 'Too many', ['answer'])
    assert data.save_trivia(1, 'Question 0', ['updated'])
    assert len(data.trivia_questions(1)) == MAX_CUSTOM_TRIVIA
    assert next(row for row in data.trivia_questions(1) if row['question'] == 'Question 0')['answers'] == ['updated']
    assert data.save_trivia(2, 'Other server', ['other'])
