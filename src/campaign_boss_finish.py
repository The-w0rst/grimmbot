"""Original non-graphic cinematic boss defeats for the owner's private finish control."""

BOSS_DEFEATS = (
    "The boss steps on an empty soda can, executes a spectacular unintended pirouette, and powers down in shame.",
    "A holographic banana peel trips the boss's targeting software. Its own dramatic entrance music plays backward.",
    "The boss challenges a vending machine to a duel. The vending machine wins by dispensing exact change.",
    "An emergency disco protocol activates; after thirty seconds of compulsory dancing, the boss runs out of battery.",
    "A delivery drone mistakes the boss for a parcel and wraps it in a giant inflatable shipping bag.",
    "The boss unveils its final form, but the projection loads a rubber duck wearing sunglasses instead.",
    "A rogue karaoke terminal locks the boss into an impossibly high note until its power cells safely shut down.",
    "The boss attempts a fearsome stomp, catches a loose shopping trolley, and rolls gracefully into a charging dock.",
    "A runaway street sweeper polishes the boss until its own reflection distracts it into surrender.",
    "The boss's dramatic smoke machine fills the arena with soap bubbles. Its retreat is accompanied by applause.",
    "A mistaken maintenance update renames the boss 'Unskippable Tutorial' and places it in permanent demonstration mode.",
    "The boss summons reinforcements, but a catering bot arrives with sandwiches and an invoice it cannot afford.",
    "A giant neon traffic cone lowers onto the boss like a ceremonial hat. It accepts defeat with surprising dignity.",
    "The boss fires up its intimidating theme song; the speakers connect to an elevator playlist and its morale collapses.",
    "A tiny sanitation robot demands the boss move its enormous feet. The boss obeys, then gets stuck in a revolving door.",
    "The boss attempts a heroic backflip, lands on a rooftop trampoline, and is gently launched into a padded recycling bin.",
    "Its holographic minions unionize mid-monologue, vote for a lunch break, and leave the boss to concede.",
    "A street artist sets the boss's armor display to 'embarrassing slideshow.' It turns itself off before the next picture.",
    "An automated crossing guard flashes STOP. The boss takes the instruction far too literally and enters standby.",
    "Curse drops a sushi wrapper onto the boss's sensor. The boss spends its last charge trying to scan the ingredients.",
)


def boss_defeat(rng):
    return BOSS_DEFEATS[rng.randint(0, len(BOSS_DEFEATS) - 1)]
