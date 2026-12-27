import discord
from discord.ext import commands
import asyncio
import random
import sqlite3
from src.judge_cases import JudgeCaseStore, JudgeCaseError, MAX_SUBJECT

COG_VERSION = "1.0"

PERSONALITIES = {
    "Grimm": {
        "prefix": "Grimm drawls, ",
        "style": "ominous and sarcastic",
    },
    "Bloom": {
        "prefix": "Bloom chirps, ",
        "style": "playful and loving",
    },
    "Curse": {
        "prefix": "Curse snickers, ",
        "style": "chaotic and blunt",
    },
}


# Extensive ruling responses for each persona.
JUDGE_LINES = {
    "Grimm": {
        "User1": [
            "User1 makes a sharper case. Bones don't lie.",
            "I grudgingly nod to User1's logic.",
            "User1's words sting truer than yours.",
            "Seems User1 dug the deeper grave for this issue.",
            "The reaper votes User1—deal with it.",
            "User1's argument chills the bone in a good way.",
            "Hard to admit, but User1 is right this time.",
            "User1 swings the scythe better today.",
            "Grudging respect to User1's point of view.",
            "User1's side rattles with conviction.",
            "I've heard worse than User2, but User1 wins.",
            "User1's logic hits like a tombstone.",
            "User1 edges out with grim certainty.",
            "My bones vote for User1's stance.",
            "Can't deny User1's eerie accuracy here.",
            "User1 dug up stronger evidence.",
            "The shadows lean toward User1's side.",
            "User1 buries User2 in this debate.",
            "User1's case rings hollow—in a good way.",
            "In this crypt, User1 stands tallest.",
        ],
        "Both should compromise": [
            "Neither of you impresses the bone pile.",
            "I've seen corpses with better arguments; call it even.",
            "Both cases clatter weakly—try again.",
            "No winner here. Just echoes in the crypt.",
            "You're both partially right and terribly wrong.",
            "This stalemate bores even me.",
            "Settle it yourselves, I need a nap.",
            "A draw. Now leave me to my gloom.",
            "Not convinced by either bony argument.",
            "Both sides creak equally.",
            "I shrug my ribs—it's a tie.",
            "Neither side has meat on these bones.",
            "Let's call it an undead heat.",
            "Both stumble in this grave debate.",
            "You're both doomed to mediocrity.",
            "I'm not picking a side. Deal with it.",
            "Equally convincing, which is to say barely at all.",
            "Call it a draw before I rot further.",
            "No clear victor emerges from this crypt dust.",
            "This argument is deadlocked like my heart.",
        ],
        "User2": [
            "User2's point rattles stronger today.",
            "I side with User2's grim reasoning.",
            "User2's stance has a chilling logic.",
            "User2 digs up the better evidence.",
            "The darkness favors User2's angle.",
            "User2's argument cuts deeper than yours.",
            "Hard truths lean toward User2.",
            "User2 buries User1 in wit.",
            "User2's words strike like a scythe.",
            "User2 casts a longer shadow here.",
            "User2 wins this morbid match.",
            "Bones agree with User2 today.",
            "User2 holds the stronger skeleton.",
            "User2 whispers the harsher truth.",
            "User2's case is carved in stone.",
            "I'm siding with User2's dark logic.",
            "User2 sounds slightly less foolish.",
            "The crypt echoes User2's perspective.",
            "User2's argument is the final nail.",
            "User2 claims victory from the grave.",
        ],
    },
    "Bloom": {
        "User1": [
            "User1's kindness shines brighter!",
            "I'm swayed by User1's cheerful spirit.",
            "User1 sparkles with convincing points.",
            "Going with User1 because love wins!",
            "User1's stance blooms beautifully.",
            "User1 wraps the issue in warm hugs.",
            "Gotta side with User1's sunny outlook.",
            "User1 just sounds sweeter to me.",
            "User1's heart is in the right place.",
            "User1 wins with wholesome vibes.",
            "I'll dance with User1's logic today.",
            "User1's approach sings to my heart.",
            "User1's words smell like fresh flowers!",
            "I feel User1's points buzzing happily.",
            "User1 has that spark of joy I adore.",
            "My petals point toward User1's side!",
            "User1 sprinkles more optimism around.",
            "User1's angle glitters a bit brighter.",
            "User1 radiates the sweetest reasoning.",
            "I pick User1 with a sunny grin!",
        ],
        "Both should compromise": [
            "Oh gosh, you both make some sense!",
            "Let's meet in the middle and hug it out.",
            "Neither side totally wins my heart.",
            "Can't we all hold paws and agree?",
            "This debate needs more positivity from both.",
            "It's a draw—time for group snacks!",
            "How about you both take a deep breath?",
            "I say compromise, then we all sing.",
            "Both of you sparkle about the same.",
            "Hard to choose, so let's tie a ribbon on it.",
            "Equal parts lovely and messy—call it a tie.",
            "Neither argument fully won me over.",
            "Let's decide later over cupcakes!",
            "Both of your hearts seem in the right place.",
            "I can't decide, so let's hug!",
            "You're both right and wrong together.",
            "How about a group handshake instead?",
            "Tie game! Everyone gets a flower!",
            "We need more harmony—no winner here.",
            "I'm undecided, but still cheering for you!",
        ],
        "User2": [
            "User2's passion steals the spotlight!",
            "I feel the warmth in User2's side more.",
            "User2 shines with heartfelt conviction.",
            "Gonna back User2's sparkling wisdom.",
            "User2's view blooms with promise.",
            "User2 wraps this up in a bow nicely.",
            "I sense more joy in User2's angle.",
            "User2's reasoning is a bouquet of logic.",
            "My heart flutters toward User2 today.",
            "User2 sings the sweeter tune here.",
            "I can't resist User2's loving approach.",
            "User2 fills me with colorful hope.",
            "I'm handing the victory flower to User2.",
            "User2's side sparkles brighter.",
            "User2 beams with the better answer.",
            "My vote twirls toward User2!",
            "User2 pours on the cheerful evidence.",
            "I dance with User2's viewpoint.",
            "User2 radiates vibrant reasoning.",
            "User2's spirit wins my vote!",
        ],
    },
    "Curse": {
        "User1": [
            "Fine, User1 makes more sense. Ugh.",
            "Guess I'll side with User1 this time.",
            "User1 isn't totally wrong for once.",
            "User1 claws ahead just barely.",
            "Even I admit User1's argument scratches deeper.",
            "User1's logic doesn't stink—surprise!",
            "User1 shows sharper claws in this fight.",
            "User1 wins, so stop whining, User2.",
            "Yep, User1 takes it. Don't get cocky.",
            "User1's side doesn't completely bore me.",
            "User1 just edges out with less nonsense.",
            "Ugh, User1 actually has a point.",
            "User1's case hits harder, like a hairball.",
            "I begrudgingly vote User1.",
            "User1's argument hisses louder.",
            "User1 pounces on the better logic.",
            "Looks like User1 snags the win.",
            "Fine. User1. Happy now?",
            "User1 scratches out a narrow victory.",
            "User1's angle is slightly less annoying.",
        ],
        "Both should compromise": [
            "Meh, you're both equally irritating.",
            "Can't decide, so you both lose.",
            "This debate bores my whiskers off.",
            "Neither of you earns a full hiss or purr.",
            "Tie. Now feed me.",
            "Both of you talk too much.",
            "I'm not impressed by either side.",
            "You're both wrong enough to tie.",
            "Whatever, call it even and move on.",
            "Not picking a side—go chase a laser pointer.",
            "Equal parts annoying, so it's a draw.",
            "Yawn. Wake me when you make sense.",
            "Neither side earns my precious energy.",
            "I'll flip a coin—nope, tie it is.",
            "Both fail to scratch an itch.",
            "No winner, just noise in my ears.",
            "You're both lacking sparkle today.",
            "Come back with better arguments.",
            "Tie, because I said so.",
            "I'm undecided and uninterested.",
        ],
        "User2": [
            "User2 wins. Don't make me repeat it.",
            "I side with User2 just to spite you.",
            "User2's point has sharper claws.",
            "User2 annoys me less, so there.",
            "I'll throw my vote to User2 today.",
            "User2 purrs with better logic.",
            "User2's case smells less fishy.",
            "User2 scratches out the win easily.",
            "Yeah yeah, User2 takes this round.",
            "User2 outwits User1, shockingly.",
            "The cat chooses User2—deal with it.",
            "User2's stance claws through the nonsense.",
            "User2 slinks ahead with a clever swipe.",
            "User2 meows a stronger argument.",
            "User2's reasoning makes more sense to me.",
            "User2 sinks fangs into the issue better.",
            "Fine, User2 has the upper paw.",
            "User2 leaps to victory here.",
            "User2 wins—now leave me alone.",
            "User2 has the edge, annoyingly enough.",
        ],
    },
}


POSITIVE_WORDS = {
    "please",
    "thank",
    "thanks",
    "sorry",
    "apologize",
    "love",
    "appreciate",
}

NEGATIVE_WORDS = {
    "hate",
    "stupid",
    "idiot",
    "terrible",
    "awful",
    "bad",
}


class JudgeCog(commands.Cog):
    """Private, persistent, opt-in judgement workflow for the Goon Squad."""

    def __init__(self, bot: commands.Bot, store=None):
        self.bot = bot
        self.store = store or JudgeCaseStore()
        self.persona = getattr(bot, "squad_persona", "grimm")
        self.prefix = {"grimm": "!", "bloom": "*", "curse": "?"}.get(self.persona, "!")

    def _score_statement(self, text: str) -> int:
        """Return a simple score for ``text`` based on length and keywords."""
        words = [w.strip(".,!?\"'").lower() for w in text.split()]
        score = len(words)
        score += sum(2 for w in words if w in POSITIVE_WORDS)
        score -= sum(2 for w in words if w in NEGATIVE_WORDS)
        return score

    def _decide_vote(self, side1: str, side2: str) -> str:
        """Choose a winner by comparing keyword-weighted scores."""
        score1 = self._score_statement(side1)
        score2 = self._score_statement(side2)
        if abs(score1 - score2) <= 1:
            return "Both should compromise"
        return "User1" if score1 > score2 else "User2"

    def _format_reason(self, persona: str, vote: str) -> str:
        info = PERSONALITIES[persona]
        line = random.choice(JUDGE_LINES[persona][vote])
        return f"{info['prefix']}{line}"

    def _verdict(self, side1, side2):
        """One transparent offline comparison, presented in three character voices."""
        vote = self._decide_vote(side1, side2)
        lines = [f"**{persona}**: {self._format_reason(persona, vote)}" for persona in PERSONALITIES]
        verdict = "Both should compromise" if vote == "Both should compromise" else f"{vote} has the stronger score"
        return ("**Private playful verdict** (not a moderation decision)\n"
                "This compares a simple offline score of statement length and word choice; "
                "the three characters present the same score, not independent votes.\n\n"
                + "\n\n".join(lines) + f"\n\nResult: **{verdict}**.")

    async def _send_dm(self, user_id, message):
        try:
            user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
            if getattr(user, "bot", False):
                return False
            await user.send(message, allowed_mentions=discord.AllowedMentions.none())
            return True
        except (discord.HTTPException, AttributeError):
            return False

    def _instruction(self, case, user_id):
        number = 1 if case.user1 == user_id else 2
        other = case.user2 if number == 1 else case.user1
        return (
            f"Private {'appeal' if case.parent_id else 'judgement'} request: **{case.id}**.\n"
            f"Subject: {case.subject}\n"
            f"You are User{number}; the other participant is <@{other}>.\n"
            "Only the two named participants can submit. This is optional; "
            "your raw statement is not shared with the other member or an AI provider.\n"
            f"DM me `{self.prefix}judgereply {case.id} <your side>` to opt in and submit. "
            f"To decline or withdraw, DM `{self.prefix}judgecancel {case.id}`.\n"
            "No time limit. The case waits until both reply, even after a restart."
        )

    async def _invite(self, case):
        sent = []
        if case.state == "pending":
            for user_id in (case.user1, case.user2):
                if not case.submitted(user_id):
                    sent.append(await self._send_dm(user_id, self._instruction(case, user_id)))
        return all(sent)

    def _summary(self, case, user_id):
        number = 1 if case.user1 == user_id else 2
        other = case.user2 if number == 1 else case.user1
        status = (
            f"**Case {case.id} — {case.state}** (you are User{number})\n"
            f"Subject: {case.subject}\n"
            f"Your statement: {'received' if case.submitted(user_id) else 'not received'}; "
            f"other participant: {'received' if case.submitted(other) else 'not received'}."
        )
        if case.state == "pending":
            return status + "\n\n" + self._instruction(case, user_id)
        if case.state == "decided":
            status += "\n\n" + case.verdict
            if case.parent_id is None:
                status += f"\nDM `{self.prefix}appeal {case.id}` to request one optional appeal with fresh statements."
        return status

    async def _private_only(self, ctx):
        if ctx.guild is not None:
            await ctx.send("This action is private. DM this bot instead; don't post statements in the server.")
            return False
        return not getattr(ctx.author, "bot", False)

    async def _store_error(self, ctx):
        await ctx.send("The private case store is temporarily unavailable. No private details were posted; retry later.")

    @commands.command(name="judge")
    @commands.cooldown(1, 60, commands.BucketType.user)
    async def judge(self, ctx, users: commands.Greedy[discord.Member] = None, *, issue: str = ""):
        """Open a private case: mention one other member and provide a brief, non-sensitive subject."""
        users = users or []
        if ctx.guild is None or not users or not issue.strip() or len(issue.strip()) > MAX_SUBJECT:
            await ctx.send(f"Usage in a server: `{self.prefix}judge @member <brief subject>`. "
                           "Keep the subject generic; both participants' actual statements are private DMs.")
            return
        if len(users) == 1:
            user1, user2 = ctx.author, users[0]
        elif len(users) == 2 and getattr(getattr(ctx.author, "guild_permissions", None), "administrator", False):
            user1, user2 = users
        else:
            await ctx.send("Choose one other member; only a server administrator can invite two other members.")
            return
        if (user1.id == user2.id or user1.bot or user2.bot
                or any(getattr(getattr(m, "guild", None), "id", None) != ctx.guild.id for m in (user1, user2))):
            await ctx.send("Choose two different human members of this server.")
            return
        try:
            case, created = await asyncio.to_thread(self.store.create, ctx.guild.id, self.persona, user1.id, user2.id, issue)
        except JudgeCaseError as exc:
            await ctx.send(str(exc))
            return
        except (OSError, sqlite3.Error):
            await self._store_error(ctx)
            return
        if case.persona != self.persona:
            await ctx.send("A matching private case already exists on another squad bot. "
                           "Participants can use that bot's private judgement status command.")
            if case.participant(ctx.author.id):
                other_prefix = {"grimm": "!", "bloom": "*", "curse": "?"}[case.persona]
                await self._send_dm(
                    ctx.author.id, f"The existing case is on {case.persona.title()}. "
                    f"DM that bot `{other_prefix}judgestatus` to resume."
                )
            return
        if case.state != "pending":
            await ctx.send("A matching private case already exists. Participants can use private judgement status.")
            return
        if not created:
            await ctx.send(f"Existing private case still pending. DM me `{self.prefix}judgestatus` to resume; no duplicate invitation was sent.")
            return
        delivered = await self._invite(case)
        note = "Private case saved."
        if delivered:
            note += " Check the bot's DMs. No public statements or verdicts are posted."
        else:
            note += f" Some DMs could not be delivered. Participants can DM me `{self.prefix}judgestatus` to resume."
        await ctx.send(note)

    @commands.command(name="judgereply")
    async def judge_reply(self, ctx, case_id: str = "", *, statement: str = ""):
        """DM the named case code and your statement. Pending cases never time out."""
        if not await self._private_only(ctx):
            return
        if not case_id.strip() or not statement.strip():
            await ctx.send(f"Usage: `{self.prefix}judgereply <case code> <your side>`. "
                           f"Use `{self.prefix}judgestatus` to find your cases.")
            return
        try:
            case, outcome = await asyncio.to_thread(self.store.submit, case_id, self.persona, ctx.author.id,
                                                    statement, self._verdict)
        except JudgeCaseError as exc:
            await ctx.send(str(exc))
            return
        except (OSError, sqlite3.Error):
            await self._store_error(ctx)
            return
        if outcome == "resolved":
            # Persist verdict first; a failed DM can always be retrieved with judgestatus.
            await ctx.send(self._summary(case, ctx.author.id), allowed_mentions=discord.AllowedMentions.none())
            other = case.user2 if ctx.author.id == case.user1 else case.user1
            delivered = await self._send_dm(other, self._summary(case, other))
            if not delivered:
                await ctx.send("The verdict is saved. The other participant can retrieve it privately later.")
        elif outcome == "saved":
            await ctx.send("Your statement is saved privately. The case will wait for the other participant, without a timeout.")
        elif outcome == "duplicate":
            await ctx.send("Your statement is already saved; no duplicate was added. The case is still pending.")
        else:
            await ctx.send("This case is closed. Use private judgement status to review it.")

    @commands.command(name="judgestatus")
    async def judge_status(self, ctx, case_id: str = ""):
        """DM to list your own case codes, or view the saved status/verdict of one case."""
        if not await self._private_only(ctx):
            return
        try:
            if case_id.strip():
                case = await asyncio.to_thread(self.store.get, case_id, self.persona, ctx.author.id)
                await ctx.send(self._summary(case, ctx.author.id), allowed_mentions=discord.AllowedMentions.none())
                return
            cases = await asyncio.to_thread(self.store.list, self.persona, ctx.author.id)
        except JudgeCaseError as exc:
            await ctx.send(str(exc))
            return
        except (OSError, sqlite3.Error):
            await self._store_error(ctx)
            return
        if not cases:
            await ctx.send("No private judgement cases are assigned to you on this bot.")
            return
        chunks = [f"**Your private cases** — DM `{self.prefix}judgestatus <case code>` to view one."]
        for case in cases:
            label = f"{case.id} — {case.state}" + (" (appeal)" if case.parent_id else "")
            if len(chunks[-1]) + len(label) + 1 > 1800:
                chunks.append("**Your private cases (continued)**")
            chunks[-1] += "\n" + label
        for page in chunks:
            await ctx.send(page)

    @commands.command(name="judgecancel")
    async def judge_cancel(self, ctx, case_id: str = ""):
        """DM to cancel your pending judgement case. Either participant may cancel."""
        if not await self._private_only(ctx):
            return
        if not case_id.strip():
            await ctx.send(f"Usage: `{self.prefix}judgecancel <case code>`.")
            return
        try:
            case, changed = await asyncio.to_thread(self.store.cancel, case_id, self.persona, ctx.author.id)
        except JudgeCaseError as exc:
            await ctx.send(str(exc))
            return
        except (OSError, sqlite3.Error):
            await self._store_error(ctx)
            return
        await ctx.send("Case cancelled. Submitted statements were removed." if changed else "Case was already cancelled.")
        if changed:
            other = case.user2 if ctx.author.id == case.user1 else case.user1
            await self._send_dm(other, f"Private case {case.id} was cancelled. No verdict was issued.")

    @commands.command(name="appeal")
    async def appeal(self, ctx, case_id: str = "", *, legacy_issue: str = ""):
        """DM to request one appeal of a decided case, with fresh statements from both participants."""
        if not await self._private_only(ctx):
            return
        if not case_id.strip() or legacy_issue:
            await ctx.send(f"Usage: `{self.prefix}appeal <case code>`. Find the code with private judgement status.")
            return
        try:
            case, created = await asyncio.to_thread(self.store.appeal, case_id, self.persona, ctx.author.id)
        except JudgeCaseError as exc:
            await ctx.send(str(exc))
            return
        except (OSError, sqlite3.Error):
            await self._store_error(ctx)
            return
        if case.state == "pending":
            if created:
                delivered = await self._invite(case)
                result = "Appeal opened."
                if not delivered:
                    result += " Some DMs could not be sent; participants can retrieve the case with private judgement status."
            else:
                result = "Existing appeal resumed; no duplicate invitation was sent."
            await ctx.send(result)
        await ctx.send(self._summary(case, ctx.author.id), allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot):
    await bot.add_cog(JudgeCog(bot))
