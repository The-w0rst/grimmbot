"""API-free, read-only dialogue grounded in committed Neon Goon City campaign state."""
from dataclasses import dataclass
import hashlib
import re

from src.campaign import quest, progress_summary
from src.campaign_progression import BOSSES, ROUTES, VILLAINS, selected_route, ending_for

# Intent matching inspects only bounded ephemeral input. No player text,
# background, journal, IDs, or raw action descriptions are interpolated in replies.
INTENT_PHRASES = {
    "health": (
        r"\b(heal|healing|health|hp|medic|medkit|injur(?:ed|y)|hurt|wounded|wounds?|recover|rest|downed)\b",
        r"\bnot feeling well\b",
    ),
    "combat": (
        r"\b(fight|combat|attack|enemy|foe|boss|battle|defend|guard|dodge|ambush|weapon|turn|tactic|strategy)\b",
        r"\bwho goes next\b",
    ),
    "deal": (
        r"\b(deal|trade|sushi|reward|loot|credits?|money|pay|payment|bargain|price|buy|sell|bribe|gift|treasure|gear)\b",
        r"\bwhat(?:'s| is) in it for\b",
    ),
    "route": (
        r"\b(quest|objective|mission|route|branch|path|choose|choice|where|go next|what next|next step|goal)\b",
        r"\bwhat (?:should|do|can) (?:i|we) do\b",
    ),
    "help": (
        r"\b(help|support|assist|advice|guide|rescue|save|protect|teamwork|favou?rs?)\b",
        r"\b(?:can|could|will|would) you\b",
    ),
    "morale": (
        r"\b(scared|afraid|nervous|worried|fear|fail|failed|failure|sorry|hope|encourage|trust|thanks|thank you|lost)\b",
    ),
    "lore": (
        r"\b(lore|story|history|past|why|who|villain|rival|city|district|character|background|remember)\b",
        r"\btell me about\b",
    ),
    "greeting": (
        r"\b(hi|hello|hey|yo|greetings)\b",
        r"\bhow are you\b",
    ),
}
INTENT_LABELS = {
    "health": "health and recovery",
    "combat": "combat and tactics",
    "deal": "supplies or bargains",
    "route": "the objective or route",
    "help": "help or advice",
    "morale": "morale",
    "lore": "the city's story",
    "greeting": "a greeting",
    "general": "general campaign dialogue",
}
INTENTS = {key: tuple(re.compile(pattern) for pattern in patterns) for key, patterns in INTENT_PHRASES.items()}

PERSONAS = ("grimm", "bloom", "curse")
# Each intent has multiple original lines, separated from the actual rules.
QUIPS = {
    "grimm": {
        "health": (
            "A heroic pose won't mend your bones. Check the saved HP and supplies before risking another turn.",
            "Keep the dramatics for the theater. A conscious squadmate is more useful than a brave casualty.",
            "A little caution costs less than a rescue. Let's look at the sheet instead of pretending injuries vanished.",
        ),
        "combat": (
            "Watch the foe, watch the turn order, and don't mistake noise for a strategy.",
            "I prefer a plan with an exit. Pick a check or attack the rules actually permit.",
            "A good defense leaves tomorrow's problems for tomorrow. No point swinging at thin air.",
        ),
        "deal": (
            "Read the terms. A promise from a fixer is worth precisely the ink it isn't written on.",
            "Keep your credits until you know what the gear actually does. I trust the inventory, not the sales pitch.",
            "Don't confuse a story offer with a confirmed reward. Check what's on the sheet.",
        ),
        "route": (
            "Start with the objective. An interesting detour is still a detour if it strands the squad.",
            "Pick a road we can finish. I'd rather have a clear plan than another speech.",
            "Think one move ahead and keep each other covered. The city won't repair itself.",
        ),
        "help": (
            "I'll talk through a safer plan. I'm not letting a squadmate run into trouble for a punchline.",
            "Fine. One practical plan: stay together, check your resources, and solve the problem in front of us.",
            "Ask before things go sideways, not afterward. A squad plan beats dragging you home.",
        ),
        "morale": (
            "We can be nervous and still make a good decision. Take a breath before the next roll.",
            "A setback doesn't make you incompetent. It makes the next decision matter.",
            "Nobody has to be invincible. Keep your head, and let the squad cover the gaps.",
        ),
        "lore": (
            "The official story and the street version rarely agree. Stick to the clues already in the journal.",
            "Neon hides plenty of ugly corners. Don't mistake a rumor for a fact.",
            "The city has layers. We can discuss what we've actually seen; the rest is still a question.",
        ),
        "greeting": (
            "Good. Another conscious squadmate. Let's keep that streak of basic competence intact.",
            "Grimm's on watch. The conversation is open; the exit is also open, just in case.",
            "Welcome to the briefing. Try not to lean on the ominous equipment.",
        ),
        "general": (
            "Tell me whether we're talking about the route, the foe, or the people we're trying to keep alive.",
            "I can offer perspective, not miracle rolls. Let's make the next decision count.",
            "The plan is simple until somebody adds theatrics. What part of the objective needs a closer look?",
        ),
    },
    "bloom": {
        "health": (
            "First, take care of yourself! Check your HP and medkits so we can make a safe recovery plan.",
            "You're allowed to need a breather. Let's use the recovery options the saved sheet actually supports.",
            "No shame in asking for help! We'll look at the party's condition and take the next safe step.",
        ),
        "combat": (
            "Okay, team! We can coordinate our turns and keep an eye on everyone's HP.",
            "Let's make a smart plan, not a reckless one. Protect the crew and choose a move the rules allow!",
            "Even a scary encounter is manageable one decision at a time. You've got teammates!",
        ),
        "deal": (
            "Let's keep the bargain fair. Check our real balance and gear before promising anything.",
            "Ooh, possibilities! But the shop and saved rewards tell us what we actually have.",
            "A kind agreement beats a sneaky surprise. Let's make sure everyone understands what they're choosing.",
        ),
        "route": (
            "Let's look at the next objective and find a way through that helps the people involved!",
            "One little step at a time! We can make a thoughtful choice and see where the saved story goes.",
            "Time for a team huddle! Which approach fits the quest and the party's strengths?",
        ),
        "help": (
            "Of course I'll help with ideas! Nobody needs to figure out the whole adventure alone.",
            "Absolutely! Let's check what we know, what we have, and the next action available.",
            "Teamwork time! Tell me what worries you most, and we'll make the next step feel smaller.",
        ),
        "morale": (
            "A rough roll isn't the end of the song. Take a breath and make the next choice together.",
            "It's okay to feel unsure. I'm rooting for the whole party, whatever the dice do.",
            "Tiny victories count, including deciding to be careful. We don't need to rush!",
        ),
        "lore": (
            "Every district has a story! The clues we've uncovered are a lovely place to start.",
            "Let's stay curious without inventing answers. What the journal already tells us matters!",
            "The city is full of people and possibilities. I want to hear the stories the quest actually reveals.",
        ),
        "greeting": (
            "Hi, squadmate! Ready for today's little piece of neon adventure?",
            "Hooray, team check-in! Let's see where the story has brought us.",
            "Hello, hello! I brought the enthusiasm; the rules can handle the dice.",
        ),
        "general": (
            "Let's talk about the route, your health, or the next challenge. I'm happy to think it through!",
            "We're writing this adventure one saved move at a time. What should we plan together?",
            "Team huddle! We can share ideas and choose the actual action when it's your turn.",
        ),
    },
    "curse": {
        "health": (
            "Check your HP before you collapse. I need functional teammates to reach the noodle bar.",
            "I'm offering recovery advice because hauling unconscious adventurers is exhausting.",
            "Look at the saved medkits, not your heroic delusions. A healthy party benefits my schedule.",
        ),
        "combat": (
            "Use the turn order. If everyone's flailing, I'm the one who misses dinner.",
            "I'll suggest caution because your survival keeps my route to the sushi counter open.",
            "Check the actual foe. This is tactical advice, not charity. I prefer leaving with my tail intact.",
        ),
        "deal": (
            "A bargain only interests me if it's useful to me. Check the real gear and credits; I'm not awarding bonus loot.",
            "I'll discuss a trade if there's a benefit for me. No imaginary payout is going into your inventory.",
            "Information, supplies, leverage. Now you're speaking my language. The saved rules still decide what you actually receive.",
        ),
        "route": (
            "I'll point out the objective because finishing it means fewer interruptions to my meals.",
            "The shortest sensible plan interests me. I have an appointment with a very comfortable cushion.",
            "We can discuss a route, provided it leads somewhere useful for me. The decision is still yours.",
        ),
        "help": (
            "I'll give you a useful hint because a capable crew improves my odds of finding good sushi. That's the arrangement.",
            "Help? Only when it benefits me. Getting this squad through the obstacle certainly does.",
            "I might offer a plan if it saves me time, effort, or a trip back through this district. Pick your next move wisely.",
        ),
        "morale": (
            "Take a breath. A panicking party is terrible company, and I am not carrying everybody.",
            "Setbacks happen. Recover your judgment so we can get back to things that matter to me.",
            "You're not finished merely because you're worried. Keep the squad moving; my nap is already late.",
        ),
        "lore": (
            "I'll discuss the clues we've earned, if knowing them helps me avoid another dead end.",
            "The city keeps secrets. I'm interested in the ones that make our next move useful, not invented gossip.",
            "Read the actual journal. Reliable information saves me time, and time is an excellent commodity.",
        ),
        "greeting": (
            "You're here. Good. A larger planning committee means more time for my sushi.",
            "Greetings, temporary business associate. I hope your route includes a sushi stop.",
            "Oh, a squadmate. What useful thing are we discussing before my next sushi break?",
        ),
        "general": (
            "Ask about an objective, a bargain, the current danger, or our condition. My sushi break is waiting.",
            "I deal in useful observations, not free miracles. Let's solve something before my sushi goes cold.",
            "Try asking a question that gets me closer to sushi. The city isn't changing just because we chat.",
        ),
    },
}

DISTRICT_LINES = {
    "grimm": (
        "The market's bad lighting makes a poor place to split up.",
        "The undercity is confusing enough without improvising unverified directions.",
        "A theater full of holograms is exactly where appearances should be doubted.",
        "The harbor calls for a clear exit plan and an eye on the crew.",
        "The forgotten metro is a bad place to assume the last obstacle will be simple.",
    ),
    "bloom": (
        "Imagine how wonderful it will be to see the market lights working again!",
        "A courier's story matters. Let's treat the information and the person carrying it with care.",
        "Those performers deserve a chance to finish their own show!",
        "I want the harbor's people to be safe while we follow the signal.",
        "Let's think about what kind of city the people above these tunnels deserve.",
    ),
    "curse": (
        "A blacked-out market is bad for refrigeration. I have a very personal reason to care.",
        "Whatever that memory shard holds, useful information could save me a lot of walking.",
        "A functional theater might finally give me a quiet place to nap between shows.",
        "A signal beneath the docks could be worth investigating, particularly this close to the fish stalls.",
        "A stable city network means reliable deliveries. An excellent reason to finish this irritating business.",
    ),
}

ROUTE_LINES = {
    "community": {
        "grimm": "The clinic needs power; protect the crew while solving the relay problem.",
        "bloom": "Getting emergency power to the clinic is a wonderful reason to work together!",
        "curse": "Power to the clinic helps the market recover. A functioning market means refrigerated fish.",
    },
    "broker": {
        "grimm": "A fixer contract deserves scrutiny. Don't count a reward until the rules actually grant it.",
        "bloom": "We can work with the fixer carefully, without forgetting the people affected by the blackout.",
        "curse": "A contract can be useful to me, but only the saved rules can confirm any payment.",
    },
    "witness": {
        "grimm": "Keep the courier protected; a memory shard isn't worth abandoning a witness.",
        "bloom": "Let's make sure the witness feels safe while we work toward the memory shard!",
        "curse": "A safe witness might be useful for information. I have no interest in losing a good lead.",
    },
    "splice": {
        "grimm": "Discretion fits this route. Keep plans grounded in the records we actually uncover.",
        "bloom": "Let's approach the hidden records carefully. Quiet teamwork counts too!",
        "curse": "Hidden records could be useful leverage for me. Quietly getting information sounds efficient.",
    },
    "liberate": {
        "grimm": "The performers' freedom is the task; don't mistake spectacle for safety.",
        "bloom": "Freeing the performers? Now that's a finale worth helping with!",
        "curse": "Free performers may leave the stage free for a peaceful nap. That's a tolerable upside.",
    },
    "deal": {
        "grimm": "Negotiation isn't permission to trust every offer. Check the actual controller objective.",
        "bloom": "Let's negotiate respectfully and remember why the stage controller matters!",
        "curse": "Access to useful equipment is a benefit. I'll discuss the deal on that basis, not for goodwill.",
    },
    "rescue": {
        "grimm": "Guide the dockworkers carefully, and don't let the signal distract us from safety.",
        "bloom": "Helping the dockworkers get somewhere safe comes first. We can follow the signal together!",
        "curse": "A functioning harbor keeps the seafood supply moving. Rescuing the workers happens to serve my interests.",
    },
    "hunt": {
        "grimm": "Intercept the rival without assuming the chase will be easy. Stay coordinated.",
        "bloom": "We can follow the rival without forgetting about the people around the docks!",
        "curse": "The signal interests me. I'll suggest pursuing it because I want answers of my own.",
    },
    "commons": {
        "grimm": "Community stewardship is a choice, not a guarantee of a painless future.",
        "bloom": "A network everyone can share is a lovely future to work toward!",
        "curse": "A shared network sounds useful if it keeps the market online and my deliveries predictable.",
    },
    "accord": {
        "grimm": "A charter needs more than pretty promises. Stay focused on the agreement the quest supports.",
        "bloom": "Let's give the factions a chance to hear each other. An agreement can make room for everyone!",
        "curse": "A public charter might make supply routes more reliable. That's the part of the agreement I care about.",
    },
}

FINISHED = {
    "grimm": (
        "The final chapter is complete. Take the win the save actually records; don't invent another reward.",
        "We made it through. You may now enjoy the rare experience of me not demanding another move.",
    ),
    "bloom": (
        "We finished the adventure! I'm so happy for the squad. Let's celebrate the ending we've actually earned!",
        "Our story reached its ending! What a lovely chance to look back at the party's choices together.",
    ),
    "curse": (
        "The campaign is over. At last, a restored city and a realistic chance at an uninterrupted meal.",
        "The finale is saved. I would like to claim all credit, but even I can't rewrite the completed record.",
    ),
}


@dataclass(frozen=True)
class ChapterContext:
    """Optional trusted catalog override, never constructed from a player's prompt."""
    title: str
    district: str
    objective: str
    foe: str
    route_label: str | None = None
    favored_skill: str | None = None
    boss_name: str | None = None


def classify_intent(prompt):
    """Use bounded lexical intent, not freeform generation or remembered text."""
    normalized = " ".join(str(prompt or "")[:1000].casefold().replace("’", "'").split())
    for intent, patterns in INTENTS.items():
        if any(pattern.search(normalized) for pattern in patterns):
            return intent
    return "general"


def _persona(character):
    key = str(character or "curse").casefold()
    return key if key in PERSONAS else "curse"


def dialogue_journal_label(prompt, character=None):
    """A controlled-vocabulary journal argument instead of raw player dialogue."""
    speaker = "Curse (narrator)" if character is None else _persona(character).title()
    return f"{speaker} — {INTENT_LABELS[classify_intent(prompt)]}"


def _chapter_context(state, override=None):
    if override is not None:
        # Only the caller's trusted campaign catalog can supply this type.
        if not isinstance(override, ChapterContext):
            raise TypeError("chapter_context must come from a trusted ChapterContext")
        return override
    current = quest(state)
    if not current:
        return None
    route = selected_route(state)
    chapter = state["chapter"]
    return ChapterContext(
        current[0], current[1], current[2], current[3],
        route.label if route else None, route.favored if route else None,
        BOSSES[chapter][0] if 0 <= chapter < len(BOSSES) else None,
    )


def _route_key(state):
    chapter = state.get("chapter", 0)
    key = state.get("routes", {}).get(str(chapter), "")
    return key if key in ROUTE_LINES else ""


def _pick(state, speaker, purpose, variants):
    """Stable rotation: adjacent saved dialogue revisions choose different lines."""
    chapter = state.get("chapter", 0)
    route = _route_key(state)
    salt = f"{speaker}|{purpose}|{chapter}|{route}".encode("utf-8")
    offset = int.from_bytes(hashlib.blake2s(salt, digest_size=4).digest(), "big")
    revision = state.get("revision", 0)
    revision = revision if isinstance(revision, int) and revision >= 0 else 0
    return variants[(revision + offset) % len(variants)]


def _district_line(state, persona, context):
    route_line = ROUTE_LINES.get(_route_key(state), {}).get(persona)
    chapter = state.get("chapter", 0)
    if route_line:
        return route_line
    variants = DISTRICT_LINES[persona]
    return variants[chapter] if 0 <= chapter < len(variants) else ""


def _objective(state, context):
    text = f"Current objective in {context.district} ({context.title}): {context.objective} Progress: {progress_summary(state)}."
    if context.route_label and context.favored_skill:
        text += f" Chosen route: {context.route_label}; its favored skill is {context.favored_skill}."
    elif not state.get("progress") and not state.get("encounter") and state["chapter"] not in state.get("route_locks", []):
        if 0 <= state["chapter"] < len(ROUTES):
            choices = [route.label for route in ROUTES[state["chapter"]].values()]
            if choices:
                text += " Classic route is available, or choose " + " or ".join(choices) + "; no branch is chosen yet."
    elif context.route_label is None:
        text += " The classic route is in progress; this chapter's route is locked."
    return text


def _player_status(state, actor_id):
    player = state.get("players", {}).get(str(actor_id)) if actor_id is not None else None
    if not player or not player.get("active"):
        return None, False
    hp, max_hp = player["hp"], player["max_hp"]
    medkits = player.get("inventory", {}).get("medkit", 0)
    text = f"Your saved sheet: {hp}/{max_hp} HP; {medkits} medkit(s)."
    if player.get("paused"):
        text += " Your character is paused."
    return text, hp <= max_hp // 2


def _recovery_options(state, actor_id):
    player = state.get("players", {}).get(str(actor_id)) if actor_id is not None else None
    if not player or not player.get("active") or player.get("paused"):
        return ""
    if player["hp"] >= player["max_hp"]:
        return "Your HP is full; no healing is needed."
    encounter = state.get("encounter")
    if encounter and (player["hp"] == 0 or state.get("turn") != str(actor_id)):
        return "Wait for a valid recovery opportunity; combat turn rules still apply."
    if any(player.get("inventory", {}).get(key, 0) for key in ("repair_patch", "medkit", "trauma_kit")):
        return "A saved healing consumable is a possible recovery option."
    if not encounter and not state.get("rested"):
        return "The party has not used its chapter rest yet."
    return "No unused recovery option is indicated on your sheet right now."


def _favor_advice(state, persona, actor_id):
    """Describe optional favor mechanics only when the committed schema supports them."""
    if "companion_favors" not in state:
        return ""
    player = state.get("players", {}).get(str(actor_id)) if actor_id is not None else None
    if not player or not player.get("active") or player.get("paused"):
        return "Companion favors require an active, unpaused party member."
    if persona in state["companion_favors"].get(str(state["chapter"]), {}):
        return f"{persona.title()}'s party favor is already used in this chapter."
    if state.get("encounter"):
        return "Companion favors are unavailable during encounters."
    if persona == "curse":
        if player["credits"] < 5:
            return "Curse's explicit recovery favor costs 5 in-game credits; you don't have enough saved credits."
        if player["hp"] >= player["max_hp"]:
            return "Curse's paid recovery favor requires missing HP; your HP is already full."
        return ("If you want my actual help, the optional `?cyberfavor Curse` costs 5 in-game credits "
                "and can heal up to 6 HP. This conversation spends nothing and heals nobody.")
    if persona == "bloom":
        if player["hp"] >= player["max_hp"]:
            return "Bloom's free recovery favor requires missing HP; your HP is already full."
        return ("You can explicitly request `?cyberfavor Bloom` for up to 4 HP of free recovery. "
                "This conversation doesn't heal anyone.")
    return ("I can offer a protective favor through `?cyberfavor Grimm`: a free ward for the next "
            "reducible hit in this chapter, up to 2 less damage (minimum 1). Talking doesn't activate the ward.")


def _enemy_status(state, context, actor_id):
    foe = state.get("encounter")
    if not foe:
        return ""
    # All enemy labels come from the trusted current quest/boss/rival catalog,
    # not arbitrary state text or a player's requested action.
    known = {context.foe, context.boss_name}
    name = foe.get("name")
    label = name if isinstance(name, str) and name in known else ("the boss" if foe.get("boss") else "the active foe")
    text = f"Active encounter: {label} ({foe['hp']}/{foe['max_hp']} HP)."
    rival = VILLAINS.get(foe.get("villain"))
    if rival:
        text += f" Rival: {rival[0]}."
    if state.get("turn") is None:
        text += " No active turn; the encounter is suspended."
    elif actor_id is not None:
        text += " Your turn." if state.get("turn") == str(actor_id) else " Wait for your turn."
    return text


def local_dialogue(state, prompt, character=None, actor_id=None, *, chapter_context=None):
    """Render one original, context-aware dialogue from a committed save.

    `character=None` is Curse's snarky narrator mode. Neither the prompt nor
    journal entries are echoed, and no campaign mechanics are changed.
    """
    persona = _persona(character)
    speaker = "Curse (narrator)" if character is None else persona.title()
    if state is None:
        return f"{speaker}: No saved campaign scene yet. Start or resume the campaign first."
    context = _chapter_context(state, chapter_context)
    if context is None:
        line = _pick(state, speaker, "finished", FINISHED[persona])
        ending = ending_for(state)
        committed = ending if state.get("ending") == ending else "The recorded ending stands."
        return f"{speaker}: {line} {committed}"
    intent = classify_intent(prompt)
    line = _pick(state, speaker, intent, QUIPS[persona][intent])
    district = _district_line(state, persona, context)
    status, low_hp = _player_status(state, actor_id)
    battle = _enemy_status(state, context, actor_id)
    details = []
    if intent == "health":
        details.append(status or "Check the saved party sheets for HP and supplies.")
        recovery = _recovery_options(state, actor_id)
        if recovery:
            details.append(recovery)
        if battle:
            details.append(battle + " Recovery options are still governed by the encounter rules.")
        elif district:
            details.append(district)
    elif battle and intent in {"combat", "help", "route", "morale", "general"}:
        details.append(battle)
        if status and (low_hp or intent == "combat"):
            details.append(status)
    else:
        if district:
            details.append(district)
        if intent in {"route", "help", "lore", "combat", "greeting", "general"}:
            details.append(_objective(state, context))
        elif intent == "deal":
            details.append("Current district: " + context.district + ". No trade or reward has been confirmed by this conversation.")
        elif low_hp and status:
            details.append(status)
    if intent in {"health", "help", "deal"}:
        favor = _favor_advice(state, persona, actor_id)
        if favor:
            details.append(favor)
    return f"{speaker}: " + " ".join([line] + details)


# Saved action reactions are deliberately short: the authoritative mechanical
# result is already sent by the cog, so narration adds only character flavor.
REACTIONS = {
    "explore": (
        "Curse peers down the street. A useful direction would be nice; I'm not sightseeing for free.",
        "Curse flicks an ear at the district. Let's inspect the objective before anyone declares a discovery.",
        "Curse surveys the route. If the next step saves me a detour, I'm listening.",
    ),
    "success": (
        "Curse nods reluctantly. Progress. At this rate I might actually get dinner.",
        "Curse's tail flicks approvingly. A useful result for once; do keep that up.",
        "Curse checks the saved outcome. Excellent, one less problem between me and a comfortable chair.",
    ),
    "setback": (
        "Curse winces. A setback. Recheck your condition before we make this more inconvenient for me.",
        "Curse sighs theatrically. That didn't go to plan. Think carefully before another attempt.",
        "Curse mutters about inefficient adventurers. The next move needs a better plan.",
    ),
    "hit": (
        "Curse watches the foe's remaining HP. A hit isn't the end of an encounter; keep the formation.",
        "Curse cracks a reluctant grin. Useful damage. Don't forget the foe is still active.",
        "Curse adjusts his perch. That connected; the turn order still matters.",
    ),
    "miss": (
        "Curse narrows his eyes. A miss doesn't make the foe disappear. Check the next available turn.",
        "Curse flicks imaginary dust from his paw. That swing was optimistic. Stay coordinated.",
        "Curse grumbles. Not the result I wanted. The active encounter still needs attention.",
    ),
    "victory": (
        "Curse flicks his tail. A confirmed victory. Finally, one less obstacle to my lunch.",
        "Curse offers a reluctant nod. The foe is down; check the saved result for anything actually earned.",
        "Curse relaxes a fraction. A battle settled correctly. That was almost efficient.",
    ),
    "retreat": (
        "Curse hisses at the retreat. Regroup and review the saved condition. I refuse to lose the route to dinner.",
        "Curse shakes off the indignity. The retreat is recorded; plan a safer return.",
        "Curse sighs. Backing out is better than pretending we won. Make the next decision count.",
    ),
    "choose": (
        "Curse marks the chosen approach in his imagination. Let's make the commitment useful to me.",
        "Curse nods at the saved route. A direction. Good; indecision wastes valuable nap time.",
    ),
    "heal": (
        "Curse checks the recorded condition. Good. A functional crew is in my interests.",
        "Curse pretends not to care, then glances at the saved HP. Keep yourself useful.",
    ),
    "rest": (
        "Curse approves of a recorded rest. Finally, a decision compatible with napping.",
        "Curse stretches lazily. Recovery is a good investment when it keeps me from dragging the party onward.",
    ),
    "favor": (
        "Curse acknowledges the recorded favor. The agreed terms stand; extra commentary adds no extra effect.",
        "Curse notes the favor in the chapter record. A conversation doesn't create another favor.",
    ),
}

# The player's action phrase appears BEFORE the engine's final dice marker.
# Inspect only the last canonical marker and its rules-generated suffix.
DICE_CHECK = re.compile(r"\bd20 \d+\+-?\d+ vs DC \d+: (success!|setback\.|hit for \d+\.|miss\.)")


def _action_outcome(state, action, result):
    if action in {"explore", "choose", "heal", "rest", "favor"}:
        return action
    if action not in {"act", "fight"} or not isinstance(result, str):
        return None
    markers = list(DICE_CHECK.finditer(result))
    if not markers:
        return None
    marker = markers[-1]
    verdict = marker.group(1)
    tail = result[marker.end():]
    if action == "act":
        if verdict == "success!":
            return "success"
        if verdict == "setback.":
            return "setback"
        return None
    if verdict == "miss." or verdict.startswith("hit for "):
        if state.get("encounter"):
            return "miss" if verdict == "miss." else "hit"
        if "The party retreats," in tail:
            return "retreat"
        if "Victory!" in tail:
            return "victory"
    return None


def action_reaction(state, action, result, actor_id=None, *, chapter_context=None):
    """One short optional local narrator line after a successful storage commit.

    `result` is the authoritative CampaignStore.apply return string, not a
    player prompt. Nothing in it is quoted back into the output.
    """
    if state is None:
        return ""
    outcome = _action_outcome(state, action, result)
    if outcome is None:
        return ""
    line = _pick(state, "curse-narrator", outcome, REACTIONS[outcome])
    context = _chapter_context(state, chapter_context)
    if context is None:
        return line + " The final chapter is complete; the recorded ending stands."
    if outcome == "explore":
        return line + " " + _district_line(state, "curse", context)
    if outcome in {"hit", "miss"}:
        return line + " " + _enemy_status(state, context, actor_id)
    if outcome in {"setback", "retreat", "heal", "rest"}:
        status, _ = _player_status(state, actor_id)
        return line + (" " + status if status else "")
    if outcome in {"success", "victory", "choose"}:
        return line + f" Current objective: {context.objective} Progress: {progress_summary(state)}."
    return line


# A single optional supporting-character reaction on consequential actions only.
COMPANION_REACTIONS = {
    "victory": ("Bloom: You did it! Let’s celebrate the work the party actually earned.",
                "Grimm: Competent. Almost disturbingly so. Keep Bloom out of the next ambush."),
    "retreat": ("Grimm: Nobody wins a fight by collapsing in the street. Regroup.",
                "Bloom: It's okay to step back. Let's check everyone's saved condition."),
    "setback": ("Bloom: That was one setback, not the whole story. We'll find another way.",
                "Grimm: A bad roll is a warning, not a verdict. Adjust the plan."),
    "choose": ("Grimm: A choice has consequences. Keep the agreed route in mind.",
               "Bloom: Let's make the path we chose count, together."),
}


def companion_reaction(state, action, result):
    """Brief supporting-character flavor; never grants resources or changes state."""
    outcome = _action_outcome(state, action, result)
    if outcome not in COMPANION_REACTIONS:
        return ""
    return _pick(state, "supporting-companion", outcome, COMPANION_REACTIONS[outcome])
