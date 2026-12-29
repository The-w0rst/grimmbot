from pathlib import Path
from unittest.mock import Mock

from PIL import Image
import pytest

import asset_setup as assets


def make_png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGBA', (120, 90), (1, 2, 3, 255)).save(path)


def test_level_one_preview_capacity_duplicates_and_global_avatars(tmp_path, monkeypatch):
    for n in range(4):
        make_png(tmp_path / 'stickers' / f'0{n}_grimm_{n}.png')
    make_png(tmp_path / 'avatars' / 'grimm.png')
    for name in ('level1-icon.png', 'level1-invite.png', 'level1-banner.png', 'level2-icon.png'):
        make_png(tmp_path / 'server' / name)
    values = {'DISCORD_TOKEN': 'goon-secret', 'GOON_APPLICATION_ID': '123',
              'GRIMM_DISCORD_TOKEN': 'grimm-secret', 'GRIMM_APPLICATION_ID': '456'}
    routes = {
        ('goon-secret', '/users/@me'): {'bot': True, 'id': '123', 'username': 'Goon'},
        ('grimm-secret', '/users/@me'): {'bot': True, 'id': '456', 'username': 'Grimm'},
        ('goon-secret', '/guilds/99'): {
            'id': '99', 'name': 'Test', 'premium_tier': 1, 'features': ['INVITE_SPLASH'],
            'roles': [{'id': '99', 'permissions': '0'}, {'id': '11', 'permissions':
                      str(assets.CREATE_EXPRESSIONS | assets.MANAGE_GUILD)}],
        },
        ('goon-secret', '/guilds/99/members/123'): {'user': {'id': '123'}, 'roles': ['11']},
        ('goon-secret', '/guilds/99/stickers'): [{'name': 'grimm_0'}] + [{'name': f'other{i}'} for i in range(12)],
        ('goon-secret', '/guilds/99/emojis'): [{'name': 'grimm_0'}, {'name': 'animated', 'animated': True}],
    }
    req = Mock(side_effect=lambda session, token, route: routes[token, route])
    monkeypatch.setattr(assets, 'request', req)
    changes, notes = assets.plan_import(None, values, tmp_path, '99', True, True, True, True)
    assert sum(change.label.startswith('Add sticker') for change in changes) == 2
    assert sum(change.label.startswith('Add emoji') for change in changes) == 3
    assert 'Boost Level 1' in ' '.join(notes) and 'Stickers: 13/15' in ' '.join(notes)
    assert 'Emojis: 1/100' in ' '.join(notes)
    assert 'Banner not unlocked' in ' '.join(notes)
    server = next(change for change in changes if change.label.startswith('Replace Level'))
    assert set(server.body) == {'icon', 'splash'}
    avatar = next(change for change in changes if 'GLOBAL' in change.label)
    assert avatar.route == '/users/@me' and avatar.method == 'PATCH'
    assert 'secret' not in repr(changes)
    assert all(call.args[2].startswith('/') and len(call.args) == 3 for call in req.call_args_list)


def test_profile_id_mismatch_rejected(tmp_path, monkeypatch):
    make_png(tmp_path / 'avatars' / 'grimm.png')
    monkeypatch.setattr(assets, 'request', lambda *a: {'bot': True, 'id': '2', 'username': 'Wrong'})
    with pytest.raises(assets.AssetError, match='does not match'):
        assets.plan_import(None, {'GRIMM_APPLICATION_ID': '1', 'GRIMM_DISCORD_TOKEN': 'secret'}, tmp_path, avatars=True)


def test_image_conversion_is_exact_and_static(tmp_path):
    path = tmp_path / '01_art.png'
    make_png(path)
    import io
    data = assets.png_bytes(path, (320, 320))
    assert len(data) < 512 * 1024
    result = Image.open(io.BytesIO(data))
    assert result.size == (320, 320) and result.getpixel((0, 0))[3] == 0
    assert assets.asset_name(path) == 'art'
    assert not assets.available(Path('/does/not/exist'))


def test_gift_emoji_prefers_persona_then_shared_and_falls_back():
    from types import SimpleNamespace as NS
    from src.custom_emoji import gift_emoji

    class Emoji:
        available = True

        def __init__(self, name):
            self.name = name

        def is_usable(self):
            return True

        def __str__(self):
            return '<:' + self.name + ':123>'

    guild = NS(emojis=[Emoji('squad_gift'), Emoji('bloom_gift')])
    assert gift_emoji(guild, 'bloom') == '<:bloom_gift:123>'
    assert gift_emoji(guild, 'curse') == '<:squad_gift:123>'
    assert gift_emoji(NS(emojis=[]), 'grimm') == '🎁'


def _mock_routes(tier, permissions, features, existing=None):
    existing = existing or []
    values = {'DISCORD_TOKEN': 'synthetic', 'GOON_APPLICATION_ID': '123'}
    routes = {
        '/users/@me': {'bot': True, 'id': '123', 'username': 'Goon', 'avatar': 'synthetic-avatar'},
        '/guilds/99': {'id': '99', 'name': 'Test', 'premium_tier': tier, 'features': features,
                       'roles': [{'id': '99', 'permissions': '0'},
                                 {'id': '11', 'permissions': str(permissions)}]},
        '/guilds/99/members/123': {'user': {'id': '123'}, 'roles': ['11']},
        '/guilds/99/stickers': existing,
        '/guilds/99/emojis': existing,
    }
    return values, Mock(side_effect=lambda session, token, route: routes[route])


def test_shipped_artwork_inventory_is_complete_and_converts():
    import hashlib
    import json
    import io
    root = assets.ASSET_ROOT / 'bundled'
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    paths = set(root.rglob('*.png'))
    assert paths == {root / key for key in manifest['files']}
    assert len(paths) == 56
    assert len(list((root / 'stickers').glob('*.png'))) == 46
    assert len(list((root / 'avatars').glob('*.png'))) == 4
    assert len({assets.asset_name(p) for p in (root / 'stickers').glob('*.png')}) == 46
    for path in paths:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest['files'][path.relative_to(root).as_posix()]
        with Image.open(path) as image:
            assert image.format == 'PNG' and not getattr(image, 'is_animated', False)
            assert not image.getexif() and not any(k in image.info for k in ('exif', 'text', 'XML:com.adobe.xmp'))
        if path.parent.name == 'stickers':
            for size, limit in (((320, 320), 512*1024), ((128, 128), 256*1024)):
                data = assets.png_bytes(path, size)
                assert len(data) <= limit, path.name
                assert Image.open(io.BytesIO(data)).size == size
        elif path.name.endswith('-banner.png'):
            assert Image.open(path).size == (960, 540)


@pytest.mark.parametrize('tier,stickers,features,fields', [
    (0, 5, [], {'icon'}),
    (1, 15, ['INVITE_SPLASH'], {'icon', 'splash'}),
    (2, 30, ['INVITE_SPLASH', 'BANNER'], {'icon', 'splash', 'banner'}),
    (3, 46, ['INVITE_SPLASH', 'BANNER'], {'icon', 'splash', 'banner'}),
])
def test_new_server_bundled_assets_by_boost_tier(monkeypatch, tier, stickers, features, fields):
    values, req = _mock_routes(tier, assets.CREATE_EXPRESSIONS | assets.MANAGE_GUILD, features)
    monkeypatch.setattr(assets, 'request', req)
    changes, notes = assets.plan_import(None, values, guild_id='99', stickers=True, emojis=True,
                                        avatars=True, server_art=True)
    assert sum(c.label.startswith('Add sticker') for c in changes) == stickers
    assert sum(c.label.startswith('Add emoji') for c in changes) == 46
    assert set(next(c.body for c in changes if c.label.startswith('Replace Level'))) == fields
    assert sum(c.label.startswith('Replace GLOBAL') for c in changes) == 1
    assert 'not configured' in ' '.join(notes)
    assert all(len(call.args) == 3 for call in req.call_args_list)


def test_missing_create_expressions_does_not_block_server_art(monkeypatch):
    values, req = _mock_routes(1, assets.MANAGE_GUILD, ['INVITE_SPLASH'])
    monkeypatch.setattr(assets, 'request', req)
    changes, notes = assets.plan_import(None, values, guild_id='99', stickers=True, emojis=True, server_art=True)
    assert len(changes) == 1 and changes[0].label.startswith('Replace Level')
    assert 'lacks Create Expressions' in ' '.join(notes)
    assert not any(call.args[2].endswith(('/stickers', '/emojis')) for call in req.call_args_list)


def test_missing_manage_server_does_not_block_expressions(monkeypatch):
    values, req = _mock_routes(1, assets.CREATE_EXPRESSIONS, ['INVITE_SPLASH'])
    monkeypatch.setattr(assets, 'request', req)
    changes, notes = assets.plan_import(None, values, guild_id='99', stickers=True, server_art=True)
    assert len(changes) == 15 and all(c.label.startswith('Add sticker') for c in changes)
    assert 'lacks Manage Server' in ' '.join(notes)


def test_existing_expressions_skipped_with_actual_bundled_names(monkeypatch):
    names = [assets.asset_name(p) for p in assets.chosen_files(assets.ASSET_ROOT, 'stickers')]
    values, req = _mock_routes(3, assets.ADMINISTRATOR, ['BANNER'], [{'name': n} for n in names])
    monkeypatch.setattr(assets, 'request', req)
    changes, notes = assets.plan_import(None, values, guild_id='99', stickers=True, emojis=True)
    assert changes == []
    assert sum(n.startswith('Skip existing') for n in notes) == 92


def test_local_override_is_explicit_and_by_canonical_name(tmp_path):
    for p in ('bundled/stickers/01_grimm.png', 'bundled/stickers/02_bloom.png',
              'stickers/99_grimm.png', 'stickers/10_curse.png',
              'bundled/server/level2-banner.png', 'server/level2-banner.png'):
        make_png(tmp_path / p)
    defaults = assets.chosen_files(tmp_path, 'stickers')
    assert [p.name for p in defaults] == ['01_grimm.png', '02_bloom.png']
    assert {p.name for p in assets.chosen_files(tmp_path, 'stickers', True)} == {
        '99_grimm.png', '02_bloom.png', '10_curse.png'}
    assert assets.chosen_files(tmp_path, 'server')[0].parent.parent.name == 'bundled'
    assert assets.chosen_files(tmp_path, 'server', True)[0].parent.parent == tmp_path


def test_revalidation_rejects_changed_plan(monkeypatch, tmp_path):
    make_png(tmp_path / 'stickers' / '01_grimm.png')
    first = assets.Change('Add emoji grimm', 'fake', '/guilds/99/emojis', {'name': 'grimm'})
    monkeypatch.setattr(assets, 'plan_import', Mock(side_effect=[([first], []), ([], [])]))
    apply = Mock()
    monkeypatch.setattr(assets, 'apply_plan', apply)
    answers = iter([False, True, False, False])
    monkeypatch.setattr(assets, 'yes', lambda prompt: next(answers))
    inputs = iter(['99', 'APPLY'])
    monkeypatch.setattr('builtins.input', lambda prompt: next(inputs))
    assert assets.interactive({}, tmp_path) == 1
    apply.assert_not_called()


def test_optional_expression_invite_is_explicit_and_not_in_default_mask():
    from urllib.parse import urlparse, parse_qs
    from src.invite_permissions import invite_url
    for preset in ('managed', 'managed_text', 'basic', 'voice', 'administrator'):
        plain = int(parse_qs(urlparse(invite_url('123', preset)).query)['permissions'][0])
        extra = int(parse_qs(urlparse(invite_url('123', preset, True)).query)['permissions'][0])
        assert extra == plain | (assets.CREATE_EXPRESSIONS if preset in ('managed', 'managed_text') else 0)
