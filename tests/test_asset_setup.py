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
        ('goon-secret', '/guilds/99'): {'id': '99', 'name': 'Test', 'premium_tier': 1, 'features': ['INVITE_SPLASH']},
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
