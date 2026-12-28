from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

import install
from cogs import permissions_cog
from src import intent_diagnostics as intent, install_preflight as preflight


def test_scope_and_default_request():
    assert intent.requested_flags("CURSE", {}) == dict(message_content=True, members=False, presences=False)
    values = {"CURSE_MEMBERS_INTENT": "true", "CURSE_PRESENCES_INTENT": "true",
              "BLOOM_MEMBERS_INTENT": "true", "BLOOM_PRESENCES_INTENT": "true"}
    assert intent.requested_flags("CURSE", values)["presences"]
    assert not intent.requested_flags("BLOOM", values)["presences"]
    assert not intent.requested_flags("GOON", values)["members"]
    assert not intent.requested_flags("CURSE", {"CURSE_PRESENCES_INTENT": "true"})["presences"]
    assert not intent.presence_scene_available(NS(intents=NS(members=True, presences=False)))
    assert intent.presence_scene_available(NS(intents=NS(members=True, presences=True)))
    assert intent.selected_bases({"CURSE_DISCORD_TOKEN"}) == ("CURSE",)


def test_capabilities_dont_conflate_local_portal_or_gateway():
    requested = intent.requested_flags("CURSE", {"CURSE_MEMBERS_INTENT": "true", "CURSE_PRESENCES_INTENT": "true"})
    rows = intent.feature_rows("CURSE", requested)
    assert all("UNVERIFIED" in row for row in rows)
    assert "BLOCKED" in intent.feature_rows("CURSE", requested, {"message_content": False})[0]
    assert "UNVERIFIED" in intent.feature_rows("CURSE", requested, {"message_content": True})[-1]
    assert all("INTENT PREREQUISITES MET" in row for row in intent.feature_rows("CURSE", requested, connected=True))
    assert "LIMITED" in intent.feature_rows("CURSE", intent.requested_flags("CURSE", {}))[-1]


@pytest.mark.parametrize("flags,members,presences,valid", [
    (1 << 18, False, False, True),
    ((1 << 19) | (1 << 15) | (1 << 13), True, True, True),
    ((1 << 18) | (1 << 14), True, True, False),
    (None, False, False, False),
    ("invalid", False, False, False),
])
def test_preflight_flags(monkeypatch, flags, members, presences, valid):
    def read(_session, _token, endpoint):
        if endpoint == "/users/@me":
            return {"bot": True, "username": "fake-secret"}
        return {"id": "42", "flags": flags}
    monkeypatch.setattr(preflight, "discord_read", read)
    result = preflight.check_token("fake-secret", "42", members, presences)
    assert result.valid == valid
    assert "fake-secret" not in str(result)
    if type(flags) is int:
        assert result.grants["presences"] == bool(flags & preflight.PRESENCES)
    else:
        assert all(value is None for value in result.grants.values())


def test_installer_online_report_matches_selected_profile(monkeypatch, capsys):
    calls = []

    def check(*args):
        calls.append(args)
        return preflight.Check(True, "Curse", "42", (), preflight.MESSAGE_CONTENT | preflight.MEMBERS | preflight.PRESENCES)
    monkeypatch.setattr(preflight, "check_token", check)
    values = {"CURSE_DISCORD_TOKEN": "fake-secret", "CURSE_MEMBERS_INTENT": "true", "CURSE_PRESENCES_INTENT": "true"}
    assert install.run_discord_checks(values, {"CURSE_DISCORD_TOKEN"})
    assert calls == [("fake-secret", "", True, True)]
    out = capsys.readouterr().out
    assert "Portal granted" in out and "INTENT PREREQUISITES MET" in out
    assert "Grimm" not in out and "fake-secret" not in out


@pytest.mark.asyncio
async def test_private_intent_command_is_gated_and_separates_other_bots(monkeypatch):
    bot = NS(intents=NS(message_content=True, members=True, presences=False), is_ready=lambda: True)
    cog = permissions_cog.PermissionsCog(bot)
    ctx = NS(send=AsyncMock())
    monkeypatch.setattr(permissions_cog, "admin_context", lambda _: False)
    await cog.intents.callback(cog, ctx)
    ctx.send.assert_not_awaited()
    monkeypatch.setattr(permissions_cog, "admin_context", lambda _: True)
    monkeypatch.setenv("CURSE_DISCORD_TOKEN", "test-secret")
    monkeypatch.setenv("CURSE_MEMBERS_INTENT", "true")
    monkeypatch.setenv("CURSE_PRESENCES_INTENT", "true")
    await cog.intents.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.call_args_list]
    out = "\n".join(pages)
    assert all(len(page) <= 1900 for page in pages)
    assert "test-secret" not in out
    assert "Goon (connected Gateway configuration)" in out
    assert "Curse (local configuration; Portal not checked)" in out
    assert "UNVERIFIED" in out


def test_wizard_retains_mixed_intents_and_preserves_unselected(monkeypatch, tmp_path):
    path = tmp_path / "setup.env"
    path.write_text('CURSE_MEMBERS_INTENT="true"\nCURSE_PRESENCES_INTENT="true"\n'
                    'GRIMM_MEMBERS_INTENT="false"\nBLOOM_MEMBERS_INTENT="true"\n')
    monkeypatch.setattr(install, "SETUP_PATH", path)
    monkeypatch.setattr(install, "prompt_choice", lambda *args: "0")
    defaults = {}

    def yes(prompt, default=True):
        defaults[prompt] = default
        if prompt.startswith("Request "):
            return default
        return prompt == "Save this configuration?"

    def credentials(values, field, *args, **kwargs):
        values[field] = "sample-" + field

    monkeypatch.setattr(install, "ask_yes", yes)
    monkeypatch.setattr(install, "prompt_discord_credentials", credentials)
    monkeypatch.setattr(install, "ask_value", lambda *args, **kwargs: "")
    monkeypatch.setattr(install, "invite_links", lambda *args: None)
    result = install.configure_env({"CURSE_DISCORD_TOKEN", "GRIMM_DISCORD_TOKEN"}, "test profile", "basic")
    assert result["CURSE_MEMBERS_INTENT"] == "true"
    assert result["CURSE_PRESENCES_INTENT"] == "true"
    assert result["GRIMM_MEMBERS_INTENT"] == "false"
    assert result["BLOOM_MEMBERS_INTENT"] == "true"
    requested = [prompt for prompt in defaults if prompt.startswith("Request ")]
    assert len(requested) == 3 and not any("Bloom" in prompt for prompt in requested)
