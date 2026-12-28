import json
from unittest.mock import MagicMock

import install
from src import api_utils, install_preflight, personality, squad_events
from src.command_routing import owner_for
from src.supervisor import Supervisor


def test_shared_api_key_overrides_separate_keys():
    env = {
        "AI_KEY_MODE": "shared", "OPENAI_API_KEY": "fake-shared",
        "GRIMM_API_KEY_1": "unused-persona-key",
    }
    for name in ("GRIMM", "BLOOM", "CURSE", "GOON"):
        assert api_utils.persona_keys(name, env) == ("fake-shared",)
    assert api_utils.persona_keys("GRIMM", {**env, "AI_KEY_MODE": "off"}) == ()
    assert api_utils.persona_keys("GRIMM", {**env, "AI_KEY_MODE": "legacy"}) == ("unused-persona-key",)


def test_discord_preflight_matches_id_and_intents(monkeypatch):
    calls = []

    def read(session, token, endpoint):
        calls.append(endpoint)
        if endpoint == "/users/@me":
            return {"id": "123", "bot": True, "username": "Grimm"}
        return {"id": "123", "flags": install_preflight.MESSAGE_CONTENT | install_preflight.MEMBERS}

    monkeypatch.setattr(install_preflight, "discord_read", read)
    result = install_preflight.check_token("fake-secret", "123", True)
    assert result.valid and result.identity == "Grimm" and result.application_id == "123"
    assert calls == ["/users/@me", "/oauth2/applications/@me"]
    assert "fake-secret" not in repr(result)
    assert not install_preflight.check_token("fake-secret", "999").valid


def test_preflight_blocks_missing_requested_intent(monkeypatch):
    def read(session, token, endpoint):
        return {"bot": True, "username": "Bloom"} if endpoint == "/users/@me" else {"id": "123", "flags": 0}
    monkeypatch.setattr(install_preflight, "discord_read", read)
    result = install_preflight.check_token("fake-token", members=True)
    assert not result.valid
    assert any("Message Content" in message for message in result.messages)
    assert any("Server Members" in message for message in result.messages)


def test_command_ownership():
    assert owner_for("!", "ask") == "grimm"
    assert owner_for("*", "hug") == "bloom"
    assert owner_for("*", "curse_cat") == "bloom"
    assert owner_for("?", "scratch") == "curse"
    assert owner_for("!", "permissions") == "goon"
    assert owner_for("~", "ask") == "goon"


def test_supervisor_restarts_only_crashed_persona_with_cap(monkeypatch, tmp_path):
    processes = []

    def spawn(*args, **kwargs):
        process = MagicMock()
        process.poll.return_value = None
        processes.append(process)
        return process

    monkeypatch.setattr("src.supervisor.subprocess.Popen", spawn)
    supervisor = Supervisor(tmp_path, "python", max_restarts=2)
    supervisor.start(now=0)
    assert len(processes) == 3
    supervisor.children["grimm"].process.poll.return_value = 1
    supervisor.tick(now=1)
    assert len(processes) == 3
    supervisor.tick(now=5)
    assert len(processes) == 3
    supervisor.tick(now=6)
    assert len(processes) == 4
    assert supervisor.alive("bloom")
    supervisor.children["grimm"].process.poll.return_value = 1
    supervisor.tick(now=7)
    supervisor.tick(now=17)
    assert len(processes) == 5
    supervisor.children["grimm"].process.poll.return_value = 1
    supervisor.tick(now=18)
    supervisor.tick(now=100)
    assert len(processes) == 5
    assert supervisor.children["grimm"].stopped


def test_personality_override_cannot_add_tools_or_permissions(tmp_path, monkeypatch):
    override = tmp_path / "personalities.local.json"
    monkeypatch.setattr(personality, "LOCAL", override)
    override.write_text(json.dumps({"bloom": {"prompt": "Friendly Bloom", "quips": ["Hello!"]}}))
    assert personality.prompt("bloom") == "Friendly Bloom"
    responses, keywords = [], {}
    personality.add_lines("bloom", responses, keywords)
    assert responses == ["Hello!"]
    override.write_text(json.dumps({"bloom": {"administrator": True, "prompt": "unsafe"}}))
    assert personality.prompt("bloom") != "unsafe"


def test_squad_scene_is_bounded_and_once_per_guild(tmp_path, monkeypatch):
    monkeypatch.setattr(squad_events, "DB_PATH", tmp_path / "scene.sqlite3")
    assert squad_events.publish(111, 222, now=1000)
    assert not squad_events.publish(111, 222, now=1010)
    first = squad_events.claim("grimm", now=1000)
    assert first[:2] == (111, 222)
    assert squad_events.claim("grimm", now=1001) is None
    assert squad_events.claim("bloom", now=1001) is None
    assert squad_events.claim("bloom", now=1002) is None
    assert squad_events.finish(first[3], first[0], first[4], True, now=1002)
    assert squad_events.claim("bloom", now=1003) is None
    assert squad_events.claim("bloom", now=1004)[:2] == (111, 222)
    assert squad_events.claim("curse", now=1040) is None
    assert squad_events.publish(111, 222, now=1061)


def test_single_key_wizard_never_prompts_for_individual_keys(monkeypatch, tmp_path, capsys):
    config = tmp_path / "setup.env"
    monkeypatch.setattr(install, "SETUP_PATH", config)
    input_answers = iter(["1", "n", "n", "", "y", "n", "n", "", "n", "n", "y"])
    secrets = iter(["shared-test-key", "discord-test-token"])
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: next(input_answers))

    def secret(prompt):
        prompts.append(prompt)
        return next(secrets)

    monkeypatch.setattr(install, "getpass", secret)
    data = install.configure_env({"GRIMM_DISCORD_TOKEN"}, "Grimm only", "basic")
    assert data["AI_KEY_MODE"] == "shared"
    assert data["GRIMM_GPT_ENABLED"] == "true"
    assert data["OPENAI_API_KEY"] == "shared-test-key"
    assert len(prompts) == 2
    assert "shared-test-key" not in capsys.readouterr().out
