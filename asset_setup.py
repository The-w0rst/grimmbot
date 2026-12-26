"""Opt-in, local-only Discord asset setup; preview then explicit approval."""
from dataclasses import dataclass
from pathlib import Path
import argparse
import base64
import io
import re

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
ASSET_ROOT = ROOT / 'assets'
API = 'https://discord.com/api/v10'
BOT_FIELDS = {'grimm': 'GRIMM_DISCORD_TOKEN', 'bloom': 'BLOOM_DISCORD_TOKEN', 'curse': 'CURSE_DISCORD_TOKEN', 'goon': 'DISCORD_TOKEN'}
STICKER_LIMITS = (5, 15, 30, 60)
EMOJI_LIMITS = (50, 100, 150, 250)


@dataclass(frozen=True)
class Change:
    label: str
    token: str
    route: str
    body: dict
    file: bytes | None = None
    method: str = 'POST'

    def __repr__(self):
        return f'Change({self.label!r})'


class AssetError(ValueError):
    """Safe, locally composed message suitable for terminal output."""


def request(session, token, route, method='GET', **kwargs):
    try:
        res = session.request(method, API + route, headers={'Authorization': 'Bot ' + token},
                              timeout=20, allow_redirects=False, **kwargs)
    except requests.RequestException:
        raise AssetError('Discord network request failed. No retry was attempted.') from None
    if res.status_code == 429:
        raise AssetError('Discord rate limit reached. Stop and retry later.')
    if not 200 <= res.status_code < 300:
        raise AssetError(f'Discord returned HTTP {res.status_code}; verify credentials, permissions and slots.')
    return res.json() if res.content else {}


def safe_files(directory):
    if not directory.is_dir() or directory.is_symlink():
        return []
    return sorted(p for p in directory.glob('*.png') if p.is_file() and not p.is_symlink())


def png_bytes(path, size, crop=False):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
        raise AssetError(f'Unsafe or oversized asset: {path.name}')
    with Image.open(path) as original:
        if original.format != 'PNG' or original.width * original.height > 16_000_000:
            raise AssetError(f'Expected a static PNG up to 16 megapixels: {path.name}')
        if getattr(original, 'is_animated', False):
            raise AssetError(f'Animated PNG is not supported by this installer: {path.name}')
        im = original.convert('RGBA')
        if crop:
            im = ImageOps.fit(im, size, Image.Resampling.LANCZOS)
        else:
            im = ImageOps.contain(im, size, Image.Resampling.LANCZOS)
            canvas = Image.new('RGBA', size)
            canvas.alpha_composite(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
            im = canvas
        buf = io.BytesIO()
        im.save(buf, format='PNG', optimize=True)
        return buf.getvalue()


def data_url(data):
    return 'data:image/png;base64,' + base64.b64encode(data).decode('ascii')


def asset_name(path):
    stem = re.sub(r'^\d+[_-]', '', path.stem)
    name = re.sub(r'[^a-z0-9_]', '_', stem.casefold()).strip('_')[:30]
    if len(name) < 2:
        raise AssetError(f'Asset needs a descriptive name: {path.name}')
    return name


def identify(session, values, key):
    field = 'DISCORD_TOKEN' if key == 'goon' else BOT_FIELDS[key]
    token = values.get(field, '')
    expected = values.get(key.upper() + '_APPLICATION_ID', '')
    if not token or not expected.isdigit():
        raise AssetError(f'{key.title()} needs a configured token and verified application ID.')
    user = request(session, token, '/users/@me')
    if not user.get('bot') or str(user.get('id')) != expected:
        raise AssetError(f'{key.title()} token does not match its configured application ID.')
    return token, str(user.get('username', key))


def plan_import(session, values, root=ASSET_ROOT, guild_id='', stickers=False, emojis=False, avatars=False, server_art=False):
    changes, notes = [], []
    if stickers or emojis or server_art:
        if not guild_id.isdigit():
            raise AssetError('Enter the numeric Discord server ID. Enable Developer Mode to copy it.')
        token, _ = identify(session, values, 'goon')
        guild = request(session, token, f'/guilds/{guild_id}')
        if str(guild.get('id')) != guild_id:
            raise AssetError('Discord server did not match the requested ID.')
        tier = min(3, max(0, int(guild.get('premium_tier', 0))))
        notes.append(f"Server: {guild.get('name', 'Unknown')} (ID {guild_id}), Boost Level {tier}.")
        files = safe_files(root / 'stickers')
        for kind, enabled, limit, dimensions, size_limit in (
            ('stickers', stickers, STICKER_LIMITS[tier], (320, 320), 512 * 1024),
            ('emojis', emojis, EMOJI_LIMITS[tier], (128, 128), 256 * 1024),
        ):
            if not enabled:
                continue
            route = f'/guilds/{guild_id}/{kind}'
            current = request(session, token, route)
            used = len([item for item in current if kind == 'stickers' or not item.get('animated', False)])
            names = {item.get('name', '').casefold() for item in current}
            remaining = max(0, limit - used)
            notes.append(f'{kind.title()}: {used}/{limit} used; {remaining} available.')
            for path in files:
                name = asset_name(path)
                if name in names:
                    notes.append(f'Skip existing {kind[:-1]} {name}.')
                    continue
                if remaining <= 0:
                    notes.append(f'No slot for {name}; keep it for later.')
                    continue
                data = png_bytes(path, dimensions)
                if len(data) > size_limit:
                    notes.append(f'Skip {name}: converted image exceeds Discord size limit.')
                    continue
                if kind == 'stickers':
                    changes.append(Change(f'Add sticker {name}', token, route, {'name': name, 'tags': '💀',
                                          'description': f'Goon Squad: {name.replace("_", " ")}'}, data))
                else:
                    changes.append(Change(f'Add emoji {name}', token, route, {'name': name, 'image': data_url(data)}))
                names.add(name)
                remaining -= 1
        if server_art:
            fields = {}
            features = set(guild.get('features', []))
            for field, filename, allowed, dimensions in (
                ('icon', f'level{tier}-icon.png', True, (512, 512)),
                ('splash', f'level{tier}-invite.png', 'INVITE_SPLASH' in features, (1920, 1080)),
                ('banner', f'level{tier}-banner.png', 'BANNER' in features or 'ANIMATED_BANNER' in features, (960, 540)),
            ):
                path = root / 'server' / filename
                if not path.is_file():
                    notes.append(f'No {filename}; leave {field} unchanged.')
                elif not allowed:
                    notes.append(f'{field.title()} not unlocked on this server; leave unchanged.')
                else:
                    fields[field] = data_url(png_bytes(path, dimensions, crop=True))
            if fields:
                changes.append(Change(f'Replace Level {tier} server artwork: {", ".join(fields)}', token,
                                      f'/guilds/{guild_id}', fields, method='PATCH'))
    if avatars:
        for key in BOT_FIELDS:
            path = root / 'avatars' / (key + '.png')
            if not path.is_file():
                notes.append(f'No {key.title()} avatar file; leave unchanged.')
                continue
            token, identity = identify(session, values, key)
            changes.append(Change(f'Replace GLOBAL bot avatar: {identity} ({key.title()})', token, '/users/@me',
                                  {'avatar': data_url(png_bytes(path, (512, 512)))}, method='PATCH'))
        notes.append('Bot avatar changes affect every server where that bot appears; missing local portraits leave existing avatars unchanged.')
    return changes, notes


def show_plan(changes, notes):
    for note in notes:
        print('  ' + note)
    for change in changes:
        print('  + ' + change.label)
    print(f'  {len(changes)} proposed changes. No files or Discord settings changed yet.')


def apply_plan(session, changes):
    for change in changes:
        if change.file is None:
            request(session, change.token, change.route, change.method, json=change.body)
        else:
            request(session, change.token, change.route, change.method, data=change.body,
                    files={'file': ('sticker.png', change.file, 'image/png')})
        print('  [ OK ] ' + change.label)


def available(root=ASSET_ROOT):
    return any(safe_files(root / name) for name in ('stickers', 'avatars', 'server'))


def yes(prompt):
    return input(prompt + ' [y/N]: ').strip().lower() in {'y', 'yes'}


def interactive(values, root=ASSET_ROOT):
    if not available(root):
        print('No local artwork yet. Add PNG files under assets/stickers, assets/avatars, or assets/server.')
        return 0
    print('\nOPTIONAL VISUAL SETUP | Discord stickers, emoji and profile art')
    stickers = yes('Install server stickers from the local pack?')
    emojis = yes('Install custom server emoji from the same pack?')
    avatars = yes('Update the configured bots\' global profile pictures?')
    server_art = yes('Apply artwork for the server\'s current Boost Level?')
    if not any((stickers, emojis, avatars, server_art)):
        return 0
    guild_id = input('  Target Discord server ID: ').strip() if stickers or emojis or server_art else ''
    try:
        with requests.Session() as session:
            session.trust_env = False
            changes, notes = plan_import(session, values, root, guild_id, stickers, emojis, avatars, server_art)
            show_plan(changes, notes)
            if not changes or input('Type APPLY to confirm these exact Discord changes: ').strip() != 'APPLY':
                print('Visual setup cancelled or no changes needed.')
                return 0
            apply_plan(session, changes)
    except AssetError as exc:
        print('Visual setup stopped: ' + str(exc))
        return 1
    except (ValueError, OSError, TypeError, KeyError):
        print('Visual setup stopped. Review the server ID, bot permissions and image files before retrying.')
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description='Preview and optionally apply local Discord art; no automatic uploads.')
    parser.parse_args()
    from install import read_existing, SETUP_PATH
    return interactive(read_existing(SETUP_PATH))


if __name__ == '__main__':
    raise SystemExit(main())
