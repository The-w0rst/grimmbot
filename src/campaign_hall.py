"""Durable local delivery of public Neon Goon City chronicle and finale records."""
import asyncio
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid

import discord

from src.campaign import CLASSES, QUESTS, LEGACY_TEST_MARK, TEST_MARK
from src.campaign_archive import hall_reset_at, hall_reset_cutoff, hall_campaign_allowed
from src.member_channels import member_readable, ordinary_roles, same_read_audience
from src.server_layout import configured_text_channel

PUBLIC_ACTIONS = frozenset({"start", "create", "choose", "explore", "act", "fight", "heal",
                            "rest", "favor", "pause", "resume", "leave", "sideeventresolve"})
RETRY = 60
LEASE = 120
HISTORY_LIMIT = 250
MAX_PENDING = 1000
MAX_DELIVERED = 250
FINALE_RESERVE = 8


def _strip_private_mark(body):
    return str(body).removeprefix(TEST_MARK + "\n").removeprefix(LEGACY_TEST_MARK + "\n")


def clean_public(body):
    body = _strip_private_mark(body)
    if re.search(r"(?:test|cheat)[ -]mode|cheat-assisted campaign|test override:|encounter override:", body, re.I):
        return ""
    return body[:1800]


def public_action(state, actor, action, result, args):
    """Only committed public mechanics, never private test output or raw intentions."""
    if action not in PUBLIC_ACTIONS:
        return ""
    if action == "start":
        return (f"**Neon Goon City begins** — difficulty {state['difficulty'].title()}, "
                f"{state['length'].title()} campaign.")
    body = _strip_private_mark(result)
    if action == "act":
        player = state.get("players", {}).get(str(actor))
        if not player or len(args) != 2:
            return ""
        skill = str(args[0]).casefold()
        if skill not in {"combat", "tech", "stealth", "talk", "medicine"}:
            return ""
        intention = " ".join(str(args[1]).split())[:180]
        prefix = f"{player['class']} attempts {intention}. "
        if not body.startswith(prefix):
            return ""
        body = f"{player['class']} attempts a {skill} check. " + body[len(prefix):]
    if action == "fight":
        body = re.sub(r"^Test override: (?:Easy|Medium|Hard) for this encounter only\. ", "", body, count=1)
    return clean_public(body)


def finale_pages(state):
    """Rank real saved characters, with chapter contributions as a count (not kills)."""
    if state["chapter"] < len(QUESTS):
        return []
    contributors = state.get("chapter_contributors", {})
    rows = []
    for member, player in state["players"].items():
        if not str(member).isdigit() or player["class"].casefold() not in CLASSES:
            continue
        count = sum(str(member) in contributors.get(str(chapter), []) for chapter in range(len(QUESTS)))
        rows.append((str(member), player, count))
    rows.sort(key=lambda row: (-row[1]["xp"], -row[2], -row[1]["level"], -row[1]["credits"], int(row[0])))
    header = (f"**Neon Hall of Heroes — campaign complete**\n"
              f"Difficulty: {state['difficulty'].title()} • Length: {state['length'].title()} • "
              f"Party victories: {state['wins']} • retreats: {state['losses']}\n"
              "Final ranking: XP, then chapters contributed, level, credits. "
              "Chapters count saved contributing membership, not kills. All saved characters included.")
    pages = [header]
    for rank, (member, player, count) in enumerate(rows, 1):
        status = "" if player.get("active") else " • left party"
        if player.get("paused"):
            status = " • paused"
        line = (f"{rank}. <@{member}> — {player['class']} • Lv {player['level']} • "
                f"{player['xp']} XP • {player['credits']} credits • {count}/{len(QUESTS)} chapters{status}")
        if len(pages[-1]) + len(line) + 1 > 1750:
            pages.append("**Neon Hall of Heroes — final ranking (continued)**")
        pages[-1] += "\n" + line
    return pages


def hall_scope(ctx):
    """Require the exact campaign and a distinct, same-audience read-only Hall."""
    try:
        guild = ctx.guild
        if guild is None:
            return None
        source = configured_text_channel(guild, "campaign", "neon-goon-city")
        dest = configured_text_channel(guild, "campaign-log", "neon-hall-of-heroes")
        if (source is None or dest is None or source.id != ctx.channel.id or source.id == dest.id
                or source.guild.id != guild.id or dest.guild.id != guild.id
                or dest.name.casefold() != "neon-hall-of-heroes"
                or sum(channel.name.casefold() == dest.name.casefold() for channel in guild.text_channels) != 1
                or source.is_nsfw() or dest.is_nsfw()
                or not member_readable(guild, source) or not member_readable(guild, dest)
                or not same_read_audience(source, dest)):
            return None
        roles = ordinary_roles(guild)
        if not roles or any(dest.permissions_for(role).send_messages for role in roles):
            return None
        perms = dest.permissions_for(guild.me)
        if not (perms.view_channel and perms.read_message_history and perms.send_messages):
            return None
        return (str(guild.id), str(source.id), str(dest.id)), dest
    except (AttributeError, OSError, ValueError, discord.HTTPException):
        return None


class HallStore:
    """Only sanitized public output while pending; erase delivered bodies."""

    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            if os.name != "nt":
                self.path.chmod(0o600)
            db.execute("""CREATE TABLE IF NOT EXISTS hall (
                id TEXT PRIMARY KEY, guild TEXT NOT NULL, source TEXT NOT NULL, dest TEXT NOT NULL,
                campaign TEXT NOT NULL, event TEXT NOT NULL, body TEXT, created REAL NOT NULL,
                retry_at REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
                lease TEXT, lease_until REAL NOT NULL DEFAULT 0,
                UNIQUE(guild,source,campaign,event))""")
            yield db

    def enqueue(self, scope, campaign, rows):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            for event, body in rows:
                if not body:
                    continue
                limit = MAX_PENDING if event.startswith("finale:") else MAX_PENDING - FINALE_RESERVE
                if db.execute("SELECT COUNT(*) FROM hall WHERE guild=? AND body IS NOT NULL",
                              (scope[0],)).fetchone()[0] >= limit:
                    continue
                ident = hashlib.sha256(":".join((*scope[:2], campaign, event)).encode()).hexdigest()[:24]
                db.execute("""INSERT OR IGNORE INTO hall(id,guild,source,dest,campaign,event,body,created)
                    VALUES(?,?,?,?,?,?,?,?)""", (ident, *scope, campaign, event, body, time.time()))
            self._prune_delivered(db, scope[0])

    @staticmethod
    def _prune_delivered(db, guild):
        # Keep recent ordinary delivery markers and two campaigns' finale markers.
        # Pending rows are never discarded; their admission is capped separately.
        db.execute("DELETE FROM hall WHERE guild=? AND body IS NULL AND event NOT LIKE 'finale:%' "
                   "AND id NOT IN (SELECT id FROM hall WHERE guild=? AND body IS NULL AND event NOT LIKE 'finale:%' "
                   "ORDER BY created DESC,rowid DESC LIMIT ?)", (guild, guild, MAX_DELIVERED))
        db.execute("DELETE FROM hall WHERE guild=? AND body IS NULL AND event LIKE 'finale:%' "
                   "AND (source,campaign) NOT IN (SELECT source,campaign FROM hall WHERE guild=? "
                   "AND event LIKE 'finale:%' GROUP BY source,campaign ORDER BY MAX(created) DESC,MAX(rowid) DESC LIMIT 2)",
                   (guild, guild))

    def claim(self, scope):
        now = time.time()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT id,body,created,attempts FROM hall
                WHERE guild=? AND source=? AND dest=? AND body IS NOT NULL
                ORDER BY created,rowid LIMIT 1""", scope).fetchone()
            if row is None:
                return None
            token = uuid.uuid4().hex
            changed = db.execute("""UPDATE hall SET lease=?,lease_until=?,attempts=attempts+1
                WHERE id=? AND retry_at<=? AND lease_until<=?""",
                                 (token, now + LEASE, row[0], now, now)).rowcount
            return (*row, token) if changed else None

    def finish(self, ident, token, delivered):
        with self._db() as db:
            if delivered:
                row = db.execute("SELECT guild FROM hall WHERE id=? AND lease=?", (ident, token)).fetchone()
                db.execute("UPDATE hall SET body=NULL, lease=NULL,lease_until=0 WHERE id=? AND lease=?",
                           (ident, token))
                if row:
                    self._prune_delivered(db, row[0])
            else:
                db.execute("""UPDATE hall SET lease=NULL,lease_until=0,retry_at=?
                    WHERE id=? AND lease=?""", (time.time() + RETRY, ident, token))

    def discard_reset_history(self, guild, cutoff):
        """Retire pre-reset Hall deliveries and undelivered bodies locally."""
        with self._db() as db:
            db.execute("DELETE FROM hall WHERE guild=? AND created<=?", (str(guild), cutoff))

    def claimed_campaign(self, ident, token):
        with self._db() as db:
            row = db.execute("SELECT campaign FROM hall WHERE id=? AND lease=?", (ident, token)).fetchone()
            return row[0] if row else None

    def forget_guild(self, guild):
        with self._db() as db:
            db.execute("DELETE FROM hall WHERE guild=?", (str(guild),))


class CampaignHall:
    def __init__(self, path, campaign_path=None):
        self.store = HallStore(path)
        self.campaign_path = Path(campaign_path) if campaign_path is not None else Path(path).with_name("campaigns.sqlite3")

    def _allowed(self, scope, campaign):
        return hall_campaign_allowed(self.campaign_path, scope[0], scope[1], campaign)

    def _enqueue(self, scope, campaign, rows):
        if self._allowed(scope, campaign):
            self.store.enqueue(scope, campaign, rows)

    def _claim_allowed(self, scope, ident, token):
        campaign = self.store.claimed_campaign(ident, token)
        return campaign is not None and self._allowed(scope, campaign)

    async def record(self, ctx, state, event, body):
        target = hall_scope(ctx)
        if not target or not state.get("campaign_id"):
            return
        try:
            await asyncio.to_thread(self._enqueue, target[0], state["campaign_id"], [(event, body)])
        except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
            pass

    async def action(self, ctx, state, action, result, args):
        body = public_action(state, ctx.author.id, action, result, args)
        if not body:
            return
        event = ("start" if action == "start" else
                 f"explore:{state['chapter']}:{state.get('routes', {}).get(str(state['chapter']), '')}"
                 if action == "explore" else f"turn:{state['revision']}")
        await self.record(ctx, state, event, body)

    async def narration(self, ctx, state, action, body):
        if action not in PUBLIC_ACTIONS:
            return
        event = (f"scene:{state['chapter']}:{state.get('routes', {}).get(str(state['chapter']), '')}"
                 if action == "explore" else f"narration:{state['revision']}")
        await self.record(ctx, state, event, clean_public(body))

    async def finale(self, ctx, state):
        target = hall_scope(ctx)
        if not target or not state.get("campaign_id"):
            return
        rows = [(f"finale:{i}", page) for i, page in enumerate(finale_pages(state))]
        if rows:
            try:
                await asyncio.to_thread(self._enqueue, target[0], state["campaign_id"], rows)
            except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
                pass

    async def recover_archived(self, ctx, campaign_store):
        """Recover recent completed campaign finals even if the Hall was unavailable at rollover."""
        target = hall_scope(ctx)
        if not target:
            return
        scope = target[0]

        def recover():
            with closing(sqlite3.connect(campaign_store.path, timeout=5)) as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaign_completed_archive'").fetchone():
                    return
                cutoff = hall_reset_at(db, scope[0])
                if cutoff is None:
                    rows = db.execute("""SELECT campaign_id,data FROM campaign_completed_archive
                        WHERE guild=? AND channel=? ORDER BY archived_at DESC LIMIT 1""", scope[:2]).fetchall()
                else:
                    rows = db.execute("""SELECT campaign_id,data FROM campaign_completed_archive
                        WHERE guild=? AND channel=? AND archived_at>?
                        ORDER BY archived_at DESC LIMIT 1""", (*scope[:2], cutoff)).fetchall()
            for campaign_id, raw in reversed(rows):
                state = json.loads(raw)
                if state.get("campaign_id") != campaign_id:
                    continue
                pages = finale_pages(state)
                self._enqueue(scope, campaign_id, [(f"finale:{i}", page) for i, page in enumerate(pages)])

        try:
            await asyncio.to_thread(recover)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            pass

    async def flush(self, ctx):
        target = hall_scope(ctx)
        if not target:
            return
        scope, channel = target
        for _ in range(5):
            try:
                cutoff = await asyncio.to_thread(hall_reset_cutoff, self.campaign_path, scope[0])
                if cutoff is not None:
                    await asyncio.to_thread(self.store.discard_reset_history, scope[0], cutoff)
                row = await asyncio.to_thread(self.store.claim, scope)
            except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
                return
            if not row:
                return
            ident, body, created, attempts, token = row
            marker = f"\n-# Hall record {ident}"
            delivered = False
            try:
                if not await asyncio.to_thread(self._claim_allowed, scope, ident, token):
                    delivered = True  # discard stale body without posting
                    continue
                current = hall_scope(ctx)
                if current is None or current[0] != scope:
                    return
                if attempts:
                    after = datetime.fromtimestamp(created - 2, timezone.utc)
                    seen = 0
                    async for msg in channel.history(limit=HISTORY_LIMIT, after=after, oldest_first=True):
                        seen += 1
                        if msg.author.id == ctx.guild.me.id and msg.content.endswith(marker):
                            delivered = True
                            break
                    if not delivered and seen == HISTORY_LIMIT:
                        return
                if not delivered:
                    current = hall_scope(ctx)
                    if current is None or current[0] != scope:
                        return
                    if not await asyncio.to_thread(self._claim_allowed, scope, ident, token):
                        delivered = True  # an explicit reset retired this claim
                        continue
                    await asyncio.wait_for(channel.send(body + marker, nonce=ident,
                                                        allowed_mentions=discord.AllowedMentions.none()), timeout=12)
                    delivered = True
            except (discord.HTTPException, asyncio.TimeoutError, OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
                return
            finally:
                try:
                    await asyncio.to_thread(self.store.finish, ident, token, delivered)
                except (OSError, sqlite3.Error):
                    pass
