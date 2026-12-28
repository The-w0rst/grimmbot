"""Curated, API-free optional encounters. No stakes, real gambling or AI required."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Choice:
    label: str
    skill: str
    reward: str
    success: str


@dataclass(frozen=True)
class Event:
    host: str
    title: str
    prompt: str
    choices: tuple
    souvenir: str | None = None


def choice(label, skill, reward, success):
    return Choice(label, skill, reward, success)


EVENTS = {
    "reaper_trial": Event("grimm", "Reaper's Trial", "Grimm unveils a relic guarded by a harmless training construct.", (
        choice("Meet the construct head-on", "combat", "credits", "Grimm nods: 'Not terrible.'"),
        choice("Disarm its control panel", "tech", "patch", "The construct bows to its new technician."))),
    "last_stand": Event("grimm", "Last Stand", "Outside battle, Grimm stages a drill in a collapsing holographic arena.", (
        choice("Practice covering the retreat", "combat", "patch", "Grimm passes you a spare emergency patch."),
        choice("Prepare a safe route for the injured", "medicine", "heal", "You demonstrate a calm, safe escape."))),
    "graveyard_gambler": Event("grimm", "Graveyard Gambler", "Grimm challenges you to a free dice trick. No wager or entry fee.", (
        choice("Spot the weighted holographic dice", "tech", "credits", "Grimm grudgingly awards fictional prize credits."),
        choice("Distract the holographic dealer", "talk", "duck", "The prize is a wonderfully ominous rubber duck."))),
    "ominous_omen": Event("grimm", "Ominous Omen", "Grimm studies a flickering district warning. Something is off.", (
        choice("Decode the strange signals", "tech", "credits", "You learn to watch enemy telegraphs before attacking."),
        choice("Scout the marked alley silently", "stealth", "patch", "You recover an abandoned repair patch without trouble."))),
    "midnight_bazaar": Event("bloom", "Midnight Bazaar", "Bloom opens a tiny pop-up stall with supplies and handmade curios.", (
        choice("Help organize the delivery crates", "tech", "patch", "Bloom rewards your help with a repair patch."),
        choice("Pitch a cheerful sales slogan", "talk", "credits", "The stall's customers love it; Bloom shares a small tip."))),
    "emergency_picnic": Event("bloom", "Emergency Picnic", "Bloom sets a table under the neon lights and invites you to take a breath.", (
        choice("Prepare a nourishing fictional snack", "medicine", "heal", "Bloom shares a restorative picnic basket."),
        choice("Set up decorations", "talk", "confetti", "Bloom gives you a packet of leftover neon confetti."))),
    "karaoke_ambush": Event("bloom", "Karaoke Ambush", "A holographic karaoke host demands a completely original performance.", (
        choice("Improvise a goofy speech", "talk", "credits", "Bloom applauds the ridiculous performance."),
        choice("Repair the glitchy stage lights", "tech", "confetti", "The lights burst into celebratory confetti."))),
    "lost_companion": Event("bloom", "Lost Companion", "A tiny digital moth has escaped into the plaza.", (
        choice("Track its glowing footprints", "stealth", "patch", "You guide the moth safely back to Bloom."),
        choice("Calm it with a gentle tune", "talk", "heal", "The grateful moth returns to its cozy cage.")), "Cyber-Moth Rescue Charm"),
    "sushi_tax": Event("curse", "Sushi Tax", "Curse demands tribute, but offers a free challenge instead of any payment.", (
        choice("Find the missing sushi menu", "stealth", "credits", "Curse pays a fictional finder's prize."),
        choice("Invent a ridiculous sushi slogan", "talk", "duck", "Curse decides the duck is a suitable tribute substitute."))),
    "cat_burglar": Event("curse", "Cat Burglar", "Curse paws at a decoy loot crate. Nothing you own is at risk.", (
        choice("Follow the decoy trail", "stealth", "credits", "You find fictional loose change in the practice crate."),
        choice("Offer a tempting toy instead", "talk", "duck", "Curse exchanges his decoy for a rubber duck."))),
    "glitch_portal": Event("curse", "Glitch Portal", "A tiny simulated dungeon portal flickers open; Curse promises it is optional.", (
        choice("Face its holographic sentinel", "combat", "credits", "The sentinel dissolves into harmless pixels."),
        choice("Patch the portal's faulty code", "tech", "patch", "The glitch collapses into a useful repair patch.")), "Glitched Portal Token"),
    "suspicious_deal": Event("curse", "Suspicious Deal", "Curse offers a silly, entirely fictional errand. No secret DM is sent.", (
        choice("Inspect the suspicious vending machine", "tech", "credits", "It prints a harmless receipt and fictional rewards."),
        choice("Negotiate for one spare supply", "talk", "patch", "Curse deigns to share a patch."))),
    "family_feud": Event("squad", "Family Feud", "Grimm and Bloom disagree over decorations while Curse makes matters worse.", (
        choice("Vote for Bloom’s flower display", "talk", "confetti", "Bloom is delighted by your support."),
        choice("Vote for Grimm’s dual-color light display", "tech", "credits", "Grimm is quietly pleased."),
        choice("Vote for Curse’s sushi fountain", "stealth", "duck", "Curse declares your taste excellent."))),
    "midnight_heist": Event("squad", "Midnight Heist", "The trio asks for your help retrieving a fictional lost relic from a practice vault.", (
        choice("Face the harmless vault guardian", "combat", "credits", "You secure the entrance for your party."),
        choice("Hack the holographic lock", "tech", "patch", "The imaginary vault opens without a scratch."),
        choice("Persuade the fictional caretaker", "talk", "credits", "The caretaker agrees to share the prop relic.")), "Midnight Practice Relic"),
    "wandering_world_boss": Event("squad", "Wandering World Boss", "The trio discovers a massive but harmless training hologram.", (
        choice("Lead a coordinated simulated assault", "combat", "credits", "The training holo-boss bows in defeat."),
        choice("Disable its unstable simulation core", "tech", "patch", "The enormous hologram shuts down safely.")), "Wandering Hologram Trophy"),
}

HOSTS = ("grimm", "bloom", "curse", "squad", "random")
REWARDS = {
    "credits": "3 spare campaign credits",
    "patch": "one repair patch (inventory cap applies)",
    "heal": "up to 3 HP; no consumable spent",
    "duck": "one rubber duck (inventory cap applies)",
    "confetti": "one neon confetti (inventory cap applies)",
}


def current_event(state):
    """Only events belonging to the current chapter are ever actionable."""
    return state.get("side_events", {}).get(str(state["chapter"]))


def event_catalog():
    lines = ["**Optional side encounters** — one offer per party/chapter; no entry fee or failure penalty."]
    for host in HOSTS[:-1]:
        names = ", ".join(event.title for event in EVENTS.values() if event.host == host)
        lines.append(f"{host.title()}: {names}")
    lines.append("Try `?cyberevent start random` or choose grimm, bloom, curse or squad.")
    return "\n".join(lines)


def offer_text(row):
    event = EVENTS[row["event"]]
    lines = [f"**{event.title}** ({event.host.title()}) — {event.prompt}",
             "Optional simulated check; no main-quest progress, combat turn or route change. Failure gives no reward."]
    for index, option in enumerate(event.choices):
        letter = "ABC"[index]
        lines.append(f"`?cyberevent choose {row['code']} {letter}` — {option.label} "
                     f"({option.skill}); reward on success: {REWARDS[option.reward]}.")
    if event.souvenir:
        lines.append(f"Success also queues the cosmetic souvenir: {event.souvenir}.")
    if event.host == "squad":
        lines.append("Squad scene: each eligible party member can make one choice or decline. No one is enrolled automatically.")
    lines.append(f"`?cyberevent decline {row['code']}` — decline your part without a reward.")
    return "\n".join(lines)


def event_status(state, viewer):
    row = current_event(state)
    if not row:
        return ("One optional side encounter is available this chapter, outside battle. "
                "`?cyberevent start random` | `?cyberevent catalog`.")
    if row["result"] != "pending":
        return "This chapter's side encounter is closed. Another is available next chapter."
    if str(viewer) not in row.get("participants", [row["actor"]]):
        return "Your party has a pending optional side encounter for other characters."
    if str(viewer) in row.get("responses", {}):
        return "You already resolved or declined your choice. Normal campaign play remains available."
    return offer_text(row)
