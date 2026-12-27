from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from discord.ext import commands

from cogs.judge_cog import JudgeCog
from src.judge_cases import JudgeCaseStore, JudgeCaseError, MAX_STATEMENT
from src.command_routing import owner_for


def case_store(tmp_path):
    return JudgeCaseStore(tmp_path / "judge_cases.sqlite3")


def scorer(side1, side2):
    return f"Private result: {'User1' if len(side1) > len(side2) else 'User2'}"


def test_shared_store_deduplicates_reversed_pair_and_persona_but_isolates_guild(tmp_path):
    store = case_store(tmp_path)
    case, new = store.create(10, "grimm", 100, 200, "A neutral subject")
    assert new
    duplicate, new = case_store(tmp_path).create(10, "curse", 200, 100, " A NEUTRAL  SUBJECT ")
    assert not new and duplicate.id == case.id and duplicate.persona == "grimm"
    separate, new = store.create(20, "curse", 100, 200, "A neutral subject")
    assert new and separate.id != case.id
    another, new = store.create(10, "grimm", 100, 200, "Another issue")
    assert new and another.id != case.id
    assert {c.id for c in store.list("grimm", 100)} == {case.id, another.id}
    assert {c.id for c in store.list("curse", 100)} == {separate.id}
    assert store.list("grimm", 300) == []


def test_no_deadline_restart_then_resolve_once_and_clear_raw_statements(tmp_path):
    store = case_store(tmp_path)
    case, _ = store.create(10, "grimm", 100, 200, "A neutral subject")
    first, result = store.submit(case.id, "grimm", 100, "My private first side", scorer)
    assert result == "saved" and first.state == "pending" and first.verdict is None
    # No task or timeout exists. A fresh process can reopen it at any future timestamp.
    with patch("time.time", return_value=4_000_000_000):
        reopened = case_store(tmp_path)
        assert reopened.get(case.id, "grimm", 100).statement1 == "My private first side"
        duplicate, result = reopened.submit(case.id, "grimm", 100, "Overwrite attempt", scorer)
        assert result == "duplicate" and duplicate.statement1 == "My private first side"
        score = MagicMock(side_effect=scorer)
        resolved, result = reopened.submit(case.id, "grimm", 200, "Second side", score)
        assert result == "resolved" and resolved.state == "decided"
        score.assert_called_once_with("My private first side", "Second side")
        assert resolved.statement1 is None and resolved.statement2 is None
        assert resolved.submitted(100) and resolved.submitted(200)
        assert reopened.get(case.id, "grimm", 200).verdict == resolved.verdict
        repeated, result = reopened.submit(case.id, "grimm", 200, "Duplicate response", score)
        assert result == "decided" and repeated.verdict == resolved.verdict
        assert score.call_count == 1


def test_two_concurrent_submissions_finish_once(tmp_path):
    store = case_store(tmp_path)
    case, _ = store.create(10, "grimm", 100, 200, "A neutral subject")
    score = MagicMock(side_effect=scorer)

    def submit(user):
        return case_store(tmp_path).submit(case.id, "grimm", user, str(user), score)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, (100, 200)))
    assert sorted(outcome for _, outcome in results) == ["resolved", "saved"]
    assert store.get(case.id, "grimm", 100).state == "decided"
    score.assert_called_once()


def test_unauthorized_account_cross_persona_cancel_and_appeal_fail_closed(tmp_path):
    store = case_store(tmp_path)
    case, _ = store.create(10, "grimm", 100, 200, "A neutral subject")
    for user, persona in ((300, "grimm"), (100, "curse")):
        for method, args in (
            (store.get, ()), (store.cancel, ()), (store.appeal, ()), (store.submit, ("side", scorer))
        ):
            with pytest.raises(JudgeCaseError, match="No case found"):
                method(case.id, persona, user, *args)
    with pytest.raises(JudgeCaseError, match="characters"):
        store.submit(case.id, "grimm", 100, "x" * (MAX_STATEMENT + 1), scorer)
    store.submit(case.id, "grimm", 100, "Private side", scorer)
    cancelled, changed = case_store(tmp_path).cancel(case.id, "grimm", 200)
    assert changed and cancelled.state == "cancelled"
    assert cancelled.statement1 is None and cancelled.verdict is None
    assert not store.cancel(case.id, "grimm", 100)[1]
    assert store.submit(case.id, "grimm", 200, "A late side", scorer)[1] == "cancelled"
    with pytest.raises(JudgeCaseError, match="decided"):
        store.appeal(case.id, "grimm", 100)


def test_appeal_requires_new_consent_once_and_keeps_original_verdict(tmp_path):
    store = case_store(tmp_path)
    case, _ = store.create(10, "grimm", 100, 200, "A neutral subject")
    store.submit(case.id, "grimm", 100, "First private side", scorer)
    original, _ = store.submit(case.id, "grimm", 200, "Second private side", scorer)
    with pytest.raises(JudgeCaseError, match="No case found"):
        store.appeal(case.id, "grimm", 300)
    appeal, created = store.appeal(case.id, "grimm", 100)
    assert created and appeal.parent_id == original.id and appeal.state == "pending"
    assert appeal.statement1 is None and appeal.statement2 is None
    duplicate, created = case_store(tmp_path).appeal(case.id, "grimm", 200)
    assert not created and duplicate.id == appeal.id
    store.submit(appeal.id, "grimm", 100, "Fresh first side", scorer)
    assert store.get(appeal.id, "grimm", 200).state == "pending"
    result, outcome = store.submit(appeal.id, "grimm", 200, "Fresh second side", scorer)
    assert outcome == "resolved" and result.state == "decided"
    assert store.get(original.id, "grimm", 100).verdict == original.verdict
    with pytest.raises(JudgeCaseError, match="once"):
        store.appeal(appeal.id, "grimm", 100)


def make_cog(tmp_path, persona="grimm"):
    guild = NS(id=10)

    def member(user_id, bot=False, admin=False):
        return NS(id=user_id, guild=guild, bot=bot, display_name=f"PrivatePerson{user_id}",
                  guild_permissions=NS(administrator=admin), send=AsyncMock())

    people = {uid: member(uid) for uid in (100, 200, 300)}
    people[300].guild_permissions.administrator = True
    fake = NS(squad_persona=persona, get_user=lambda uid: people.get(uid), fetch_user=AsyncMock())
    return JudgeCog(fake, case_store(tmp_path)), guild, people


def ctx(author, guild=None):
    return NS(author=author, guild=guild, send=AsyncMock())


def message_text(mock):
    return "\n".join(str(x.args[0]) for x in mock.await_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize("persona,prefix", [("grimm", "!"), ("bloom", "*"), ("curse", "?")])
async def test_private_entrypoints_no_public_names_statements_or_verdict(tmp_path, persona, prefix):
    cog, guild, people = make_cog(tmp_path, persona)
    public = ctx(people[100], guild)
    await cog.judge.callback(cog, public, [people[200]], issue="Generic subject")
    case, = cog.store.list(persona, 100)
    output = message_text(public.send)
    assert "Private case saved" in output
    assert "Generic subject" not in output and "PrivatePerson" not in output and case.id not in output
    for uid in (100, 200):
        invite = message_text(people[uid].send)
        assert case.id in invite and f"{prefix}judgereply" in invite and "No time limit" in invite
    # A repeated creation never sends duplicate invitations.
    await cog.judge.callback(cog, public, [people[200]], issue="Generic subject")
    assert people[100].send.await_count == people[200].send.await_count == 1
    first_dm, second_dm = ctx(people[100]), ctx(people[200])
    await cog.judge_reply.callback(cog, public, case.id, statement="Do not save this public statement")
    assert cog.store.get(case.id, persona, 100).statement1 is None
    await cog.judge_reply.callback(cog, first_dm, case.id, statement="First private statement")
    assert "wait" in message_text(first_dm.send)
    assert people[200].send.await_count == 1
    reopened = JudgeCog(cog.bot, case_store(tmp_path))
    await reopened.judge_reply.callback(reopened, second_dm, case.id, statement="Second private statement")
    result = message_text(second_dm.send)
    assert "Private playful verdict" in result
    assert "Private playful verdict" in message_text(people[100].send)
    assert "First private statement" not in result and "Second private statement" not in message_text(people[100].send)
    assert "verdict" not in message_text(public.send).lower() or "No public statements or verdicts" in message_text(public.send)
    assert "Private playful verdict" not in message_text(public.send)
    assert reopened.store.get(case.id, persona, 100).state == "decided"
    await reopened.judge_status.callback(reopened, first_dm, case.id)
    assert "Private playful verdict" in message_text(first_dm.send)


@pytest.mark.asyncio
async def test_missing_args_and_unauthorized_admin_inviter_never_sees_private_details(tmp_path):
    cog, guild, people = make_cog(tmp_path)
    public = ctx(people[300], guild)
    await cog.judge.callback(cog, public)
    assert "Usage" in message_text(public.send)
    await cog.judge.callback(cog, ctx(people[100], guild), [people[100]], issue="Self")
    assert not cog.store.list("grimm", 100)
    await cog.judge.callback(cog, public, [people[100], people[200]], issue="Private case subject")
    case, = cog.store.list("grimm", 100)
    assert people[300].send.await_count == 0
    outsider = ctx(people[300])
    await cog.judge_status.callback(cog, outsider, case.id)
    await cog.judge_cancel.callback(cog, outsider, case.id)
    await cog.judge_reply.callback(cog, outsider, case.id, statement="Imposter")
    await cog.appeal.callback(cog, outsider, case.id)
    assert message_text(outsider.send).count("No case found") == 4
    assert "Private case subject" not in message_text(outsider.send)
    for method in (cog.judge_reply, cog.judge_cancel, cog.appeal):
        await method.callback(cog, outsider)
    assert message_text(outsider.send).count("Usage") == 3
    await cog.judge_cancel.callback(cog, ctx(people[200]), case.id)
    assert case_store(tmp_path).get(case.id, "grimm", 100).state == "cancelled"


@pytest.mark.parametrize("prefix,persona", [("!", "grimm"), ("*", "bloom"), ("?", "curse")])
def test_new_commands_have_native_owner_and_optional_args(prefix, persona):
    for name in ("judge", "judgereply", "judgestatus", "judgecancel", "appeal"):
        assert owner_for(prefix, name) == persona
    assert JudgeCog.judge.clean_params["issue"].default == ""
    assert JudgeCog.judge_reply.clean_params["case_id"].default == ""
    assert all(isinstance(c, commands.Command) for c in JudgeCog.__cog_commands__)
