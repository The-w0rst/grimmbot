from dataclasses import dataclass
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

import install
from src import install_preflight as preflight, role_safety, server_layout as sl


@dataclass(eq=False)
class Target:
    id: int
    name: str
    position: int = 0
    bot: bool = False
    managed: bool = False

    def is_default(self):
        return self.name == '@everyone'

    def __ge__(self, other):
        return self.position >= other.position


def make_guild():
    everyone = Target(1, '@everyone')
    member = Target(2, 'Member', 1)
    royalty = Target(3, 'Royalty', 2)
    staff = Target(4, 'Staff', 3)
    top = Target(5, 'Goon role', 10)
    goon = Target(6, 'Goon', bot=True)
    goon.top_role = top
    goon.guild_permissions = discord.Permissions.all()
    bloom = Target(7, 'Bloom', bot=True)
    human = Target(8, 'Human')
    intake = NS(id=21, name='Intake', position=0)
    gen = NS(id=22, name='Gen pop', position=1)
    botmgmt = NS(id=23, name='Bot management', position=2)
    default = NS(id=24, name='Voice Channels', position=3)
    voice = NS(id=31, name='General', category=default, category_id=24, members=[], overwrites={}, edit=AsyncMock())
    text = NS(id=32, name='general', category=None, category_id=None, overwrites={}, edit=AsyncMock())
    text.edit.return_value = text
    guild = NS(name='Goon Squad', roles=[everyone, member, royalty, staff, top], default_role=everyone,
               me=goon, categories=[intake, gen, botmgmt, default], voice_channels=[voice], text_channels=[text],
               get_member=lambda ident: {7: bloom, 8: human}.get(ident),
               get_channel=lambda ident: {31: voice, 32: text}.get(ident), system_channel=None,
               edit=AsyncMock(), create_role=AsyncMock())
    return guild, member, royalty, staff, bloom, human, text, voice


def test_access_is_explicit_and_member_scoped(monkeypatch):
    guild, member, royalty, staff, bloom, human, *_ = make_guild()
    monkeypatch.setenv('BLOOM_APPLICATION_ID', '7')
    monkeypatch.setenv('CURSE_APPLICATION_ID', '8')
    welcome = sl.access_overwrites(guild, 'welcome', 'text')
    assert welcome[guild.default_role].view_channel is True
    assert welcome[guild.default_role].send_messages is False
    assert welcome[staff].send_messages is True
    general = sl.access_overwrites(guild, 'members', 'text')
    assert general[guild.default_role].view_channel is False
    assert general[member].send_messages is True
    private = sl.access_overwrites(guild, 'royalty', 'voice')
    assert private[royalty].connect is True
    assert member not in private and human not in private
    assert private[bloom].connect is True
    logs = sl.access_overwrites(guild, 'staff', 'text')
    assert logs[guild.default_role].view_channel is False
    assert member not in logs and royalty not in logs and staff in logs


@pytest.mark.asyncio
async def test_managed_moves_reused_channel_and_cleanup_is_opt_in():
    guild, member, royalty, staff, bloom, human, text, voice = make_guild()
    template = {'server_name': 'Goon Squad', 'roles': ['Member', 'Royalty', 'Staff'],
                'categories': {'Gen pop': [{'key': 'general', 'name': 'general', 'type': 'text', 'access': 'members'}],
                               'Bot management': []}}
    assert sl.plan_layout(guild, template, 'fresh') == []
    plan = sl.plan_layout(guild, template, 'managed')
    assert [step.kind for step in plan] == ['access']
    assert 'replace channel overrides' in plan[0].display()
    created = await sl.apply_layout(guild, plan, 'test', [])
    assert text.edit.call_args.kwargs['category'].name == 'Gen pop'
    assert text.edit.call_args.kwargs['overwrites'][member].view_channel is True
    assert created[('text', 'general')] is text
    assert [step.kind for step in sl.plan_layout(guild, template, 'managed-clean')] == ['access', 'archive']
    voice.members = [human]
    assert [step.kind for step in sl.plan_layout(guild, template, 'managed-clean')] == ['access']
    changed = sl.plan_layout(guild, template, 'managed')
    text.overwrites = {member: discord.PermissionOverwrite(view_channel=False)}
    with pytest.raises(ValueError, match='changed after preview'):
        await sl.apply_layout(guild, changed, 'test', [])


def test_staff_and_royalty_protected_even_at_zero_guild_permissions():
    for name in ['Staff', 'Royalty']:
        role = NS(name=name, permissions=discord.Permissions.none())
        assert role_safety.privileged(role)
    assert not role_safety.privileged(NS(name='Goons', permissions=discord.Permissions.none()))


def test_immediate_verification_retries_and_redacts_token(monkeypatch, capsys):
    tokens = iter(['invalid-secret', 'replacement-secret'])
    monkeypatch.setattr(install, 'getpass', lambda _: next(tokens))
    answers = iter(['42', 'y', '42'])
    monkeypatch.setattr('builtins.input', lambda _: next(answers))
    checks = iter([preflight.Check(False, '', '', ('Discord rejected the token.',)),
                   preflight.Check(False, 'Grimm', '42', ('Enable Message Content Intent in the Developer Portal.',))])
    monkeypatch.setattr(preflight, 'check_token', lambda *a: next(checks))
    values = {}
    install.prompt_discord_credentials(values, 'GRIMM_DISCORD_TOKEN', 'GRIMM', 'Token', 'Application ID', 'basic', True)
    assert values['GRIMM_DISCORD_TOKEN'] == 'replacement-secret'
    out = capsys.readouterr().out
    assert 'Discord token not verified' in out and 'Discord token accepted for Grimm' in out and '********' in out
    assert 'invalid-secret' not in out and 'replacement-secret' not in out


@pytest.mark.asyncio
async def test_new_staff_role_is_bounded_and_positioned():
    guild, member, royalty, staff, *_ = make_guild()
    guild.roles.remove(staff)
    staff.position = 1
    guild.create_role.return_value = staff
    guild.fetch_roles = AsyncMock(return_value=[*guild.roles, staff])
    guild.edit_role_positions = AsyncMock()
    plan = sl.plan_layout(guild, {'server_name': 'Goon Squad', 'roles': ['Member', 'Royalty', 'Staff'], 'categories': {}}, 'managed')
    assert [step.kind for step in plan] == ['staff-role', 'staff-position']
    await sl.apply_layout(guild, plan, 'test', [])
    perms = guild.create_role.call_args.kwargs['permissions']
    assert perms.manage_messages and perms.moderate_members and perms.kick_members and perms.ban_members
    assert not perms.administrator and not perms.manage_roles
    assert guild.edit_role_positions.call_args.kwargs['positions'] == {staff: royalty.position}


def test_backup_records_channel_overrides(tmp_path, monkeypatch):
    guild, member, royalty, staff, bloom, human, text, voice = make_guild()
    guild.id = 1234
    path = tmp_path / 'access.json'
    monkeypatch.setattr(sl, 'ACCESS_BACKUP_PATH', path)
    text.overwrites = {member: discord.PermissionOverwrite(view_channel=True)}
    plan = [sl.Change('access', text.name, 'Gen pop', access='members', channel_id=text.id, snapshot=sl.snapshot_channel(text))]
    sl.backup_access(guild, plan)
    import json
    backup = json.loads(path.read_text())['1234'][0]
    assert backup['channels'][0]['id'] == text.id
    assert backup['channels'][0]['old'][1][0][0] == member.id
