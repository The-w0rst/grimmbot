"""Curated API-free social scenes. Stable IDs are part of the saved profile format."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Branch:
    slug: str
    title: str
    description: str
    badges: tuple[str, str, str]
    dialogue: tuple[str, str, str]


@dataclass(frozen=True)
class Scene:
    slug: str
    branch: str
    title: str
    minimum: int
    prompt: str
    choices: tuple[str, str]
    outcomes: tuple[str, str]
    categories: tuple[str, str]
    keepsake: str


BRANCHES = {
    "grimm": (
        Branch("shieldbearer", "Shieldbearer", "Guard the squad and recover lost relics.",
               ("Bone Buddy", "Midnight Sentinel", "Guardian of the Graveyard"),
               ("You watch the gate; I'll watch the shadows.", "A shield is only useful when someone stands behind it.",
                "I'd trust you with the crypt. Don't tell anyone.")),
        Branch("rival", "Rival", "Win respect through riddles, challenges and dry banter.",
               ("Scythe Sidekick", "Doom Enthusiast", "Worthy Adversary"),
               ("A rival at last. Try to keep up.", "You are becoming inconveniently competent.",
                "An honest challenge is rarer than gold. Nicely done.")),
        Branch("confidant", "Confidant", "Explore the quiet side of the reaper and his fictional lore.",
               ("Graveyard Regular", "Shadow Walker", "Keeper of the Crypt"),
               ("The crypt is quieter with good company.", "Some stories are better told by candlelight.",
                "The vault has many secrets. Ours are the good kind.")),
    ),
    "bloom": (
        Branch("caretaker", "Caretaker", "Nurture a garden, rescue creatures and lend a helping hand.",
               ("Huggable Hero", "Garden Guardian", "Bloom's Blessing"),
               ("The garden is growing beautifully!", "A little kindness goes a long way.",
                "We made the whole garden bloom together!")),
        Branch("performer", "Performer", "Share jokes, put on a show and become the squad's biggest cheerleader.",
               ("Cheer Captain", "Encore Star", "Golden Microphone"),
               ("Ready for our next silly show?", "The audience requests an encore!",
                "We have a spotlight with our names on it!")),
        Branch("merchant", "Merchant's Friend", "Help the Bazaar and make fun collectible discoveries.",
               ("Boba Buddy", "Flower Crown", "Bazaar Regular"),
               ("Come look at these wonderful little treasures.", "My shop would be lost without friends like you!",
                "There is always a seat at my counter for you.")),
    ),
    "curse": (
        Branch("chaos", "Chaos Companion", "Outwit mischievous puzzles without targeting real people.",
               ("Chaos Magnet", "Yarn Menace", "Gremlin's Apprentice"),
               ("You and I have a professional arrangement. For chaos.", "That is an impressive amount of nonsense.",
                "The cat council declares you a certified menace.")),
        Branch("sushi", "Sushi Supplier", "Solve snack-related mysteries and collect fictional delicacies.",
               ("Fishbait", "Sushi Thief", "The Chosen Can Opener"),
               ("Your snack credentials have been noted.", "You may approach the sacred tuna counter.",
                "You understand the ancient art of sushi. Finally.")),
        Branch("co-conspirator", "Co-Conspirator", "Explore strange riddles, secret clues and glitch puzzles.",
               ("Pawprint Fugitive", "Cryptic Paw", "Curse's Trusted Menace"),
               ("I have a plan. It's barely legal in cat court.", "A clue for you. Don't make it embarrassing.",
                "Fine. You get the good secrets. No refunds.")),
    ),
}

PERSONA_BASE = {
    "grimm": ("Stranger", "Familiar Face", "Trusted Goon", "Grimm's Inner Circle"),
    "bloom": ("New Friend", "Petal Pal", "Bloom's Sunshine", "Bloom's Favorite"),
    "curse": ("Potential Victim", "Tolerated Human", "Sushi Accomplice", "Curse's Favorite Human"),
}

# Explicit order fixes the bit positions stored in SQLite. New scenes must append
# at the end of a persona's tuple; never reorder or recycle an existing ID.
SCENES = {
    "grimm": (
        Scene("reliquary", "shieldbearer", "The Unwatched Reliquary", 0,
              "Grimm discovers the crypt gate ajar and asks how to secure his reliquary.",
              ("Guard the gate", "Inventory the relics"),
              ("Grimm salutes silently. The gate is safe.", "A missing relic turns out to be beneath Grimm's cloak. Case closed."),
              ("care", "play"), "Iron Watch Token"),
        Scene("midnight-patrol", "shieldbearer", "Midnight Patrol", 15,
              "A lantern has gone out on the squad's fictional midnight patrol.",
              ("Relight the lantern", "Mark a safer route"),
              ("The path glows gold once again.", "Grimm pins the new route to his patrol map."),
              ("care", "play"), "Crypt Lantern"),
        Scene("lost-relic", "shieldbearer", "The Lost Relic", 35,
              "A forgotten silver emblem lies inside a maze of runic doors.",
              ("Trace the protective runes", "Solve the door's riddle"),
              ("The ward recognizes your patience.", "A skull-shaped lock politely applauds."),
              ("care", "play"), "Silver Reliquary Emblem"),
        Scene("reaper-trial", "rival", "Reaper's Trial", 0,
              "Grimm offers a harmless test of wit: challenge him or make him laugh.",
              ("Solve his bone riddle", "Offer a deliberately terrible pun"),
              ("Grimm cites your answer as annoyingly correct.", "A rare chuckle echoes through the crypt."),
              ("play", "banter"), "Bone Dice"),
        Scene("graveyard-gambler", "rival", "The Graveyard Gambler", 15,
              "Grimm challenges you to a pretend dice duel. Nothing is wagered.",
              ("Call the high roll", "Make a dramatic low-roll prediction"),
              ("He dramatically concedes your audacity.", "The dice land in a skull's eye socket. Everyone wins the joke."),
              ("play", "banter"), "Ivory Dice Charm"),
        Scene("scythe-riddle", "rival", "Scythe Council", 35,
              "A council of animated bones debates which riddle deserves to become legendary.",
              ("Present a spooky riddle", "Appoint the funniest skeleton"),
              ("The council awards you a ribbon of wit.", "Grimm's stern expression cracks for exactly one second."),
              ("conversation", "banter"), "Scythe Council Medal"),
        Scene("ominous-omen", "confidant", "Ominous Omen", 0,
              "Grimm holds up a cracked moonstone and offers two interpretations.",
              ("Listen to the old legend", "Ask whether the omen is good luck"),
              ("He tells you of a moonlit gate that never closes.", "He declares it good luck, but only if nobody tells Curse."),
              ("conversation", "banter"), "Cracked Moonstone"),
        Scene("candlelit-crypt", "confidant", "Candlelit Confession", 15,
              "Grimm is writing his fictional reaper chronicle. He asks which chapter to share.",
              ("His first patrol", "His first meeting with Bloom"),
              ("He describes the lantern that guided him home.", "Bloom offered a flower, and the crypt was never quite the same."),
              ("conversation", "care"), "Wax-Sealed Note"),
        Scene("last-stand", "confidant", "The Last Lantern", 35,
              "An old shrine remembers the squad's first fictional adventure.",
              ("Light a lantern for the squad", "Read the inscription"),
              ("Grimm stands beside you in a rare peaceful moment.", "The inscription reads: 'Nobody stands alone.'"),
              ("care", "conversation"), "Last Lantern Insignia"),
    ),
    "bloom": (
        Scene("lost-companion", "caretaker", "Lost Companion", 0,
              "Bloom spots a tiny cyber-moth stranded on a sunflower.",
              ("Build a little rescue bridge", "Lure it down with a blossom"),
              ("The moth lands on your hand and chirps happily.", "Bloom applauds the new moth sanctuary."),
              ("care", "play"), "Cyber-Moth Sticker"),
        Scene("emergency-picnic", "caretaker", "Emergency Picnic", 15,
              "Bloom sets out a picnic for the fictional garden's exhausted explorers.",
              ("Pack a surprise snack basket", "Decorate the picnic blanket"),
              ("There is enough for everyone!", "The blanket becomes the squad's new favorite picnic spot."),
              ("care", "play"), "Picnic Basket Badge"),
        Scene("garden-rescue", "caretaker", "Midnight Greenhouse", 35,
              "A tiny robotic gardener is stuck watering the same sunflower.",
              ("Gently repair its fictional timer", "Guide it toward the new seedlings"),
              ("The little gardener proudly gets to work.", "The entire greenhouse blooms in colorful gratitude."),
              ("care", "play"), "Sunflower Circuit"),
        Scene("karaoke-ambush", "performer", "Karaoke Ambush", 0,
              "Bloom asks you to join a completely original, imaginary karaoke contest.",
              ("Hum a silly invented tune", "Perform a comically dramatic pose"),
              ("The scoreboard awards maximum enthusiasm.", "Bloom declares your pose a work of theatrical art."),
              ("play", "banter"), "Paper Microphone"),
        Scene("improv-show", "performer", "Bloom's Improv Night", 15,
              "The stage curtain opens on a pretend royal court made entirely of houseplants.",
              ("Improvise the court's greeting", "Pretend to announce the dancing cactus"),
              ("A fern receives a standing ovation.", "The cactus refuses to bow but receives a flower crown."),
              ("conversation", "play"), "Encore Rosette"),
        Scene("sparkle-festival", "performer", "Sparkle Festival", 35,
              "Bloom is hosting a fictional festival talent show with Grimm and Curse.",
              ("Present a cheerful comedy routine", "Direct the reaper-cat finale"),
              ("Even Grimm offers a tiny clap.", "Curse steals the imaginary spotlight and then bows."),
              ("banter", "play"), "Golden Stage Pass"),
        Scene("midnight-bazaar", "merchant", "Midnight Bazaar", 0,
              "Bloom's shelves contain mysterious, entirely fictional curiosities.",
              ("Appraise a painted moon pendant", "Inspect the mystery boba recipe"),
              ("A tiny moon-shaped charm becomes your keepsake.", "The recipe is filed under 'boba astronomy'."),
              ("conversation", "play"), "Bazaar Loyalty Card"),
        Scene("cafe-favor", "merchant", "Boba Café Favor", 15,
              "Bloom needs help naming a new pretend café special.",
              ("Pick Cosmic Tapioca", "Pick Sunflower Swirl"),
              ("The chalkboard gains a cosmic flourish.", "The café gains its sunniest new special."),
              ("conversation", "care"), "Bloom Café Stamp"),
        Scene("treasure-map", "merchant", "The Curiosity Map", 35,
              "A paper treasure map leads to a drawer full of fictional pins.",
              ("Follow the flower landmarks", "Decode the tiny price-tag cipher"),
              ("You find the missing collection display.", "Bloom discovers a delightful hidden message."),
              ("play", "conversation"), "Merchant's Compass"),
    ),
    "curse": (
        Scene("cat-burglar", "chaos", "Cat Burglar", 0,
              "Curse sneaks off with a fictional prop gem and claims it is a loan.",
              ("Challenge him to a riddle", "Trade a pretend yarn ball"),
              ("Curse returns the prop with exaggerated dignity.", "He happily accepts the yarn. The gem was plastic."),
              ("play", "banter"), "Cat Burglar Pin"),
        Scene("vending-court", "chaos", "Vending Machine Tribunal", 15,
              "Curse has put a fictional vending machine on trial for refusing catnip.",
              ("Defend the machine", "Appoint a toy mouse as judge"),
              ("The court acquits the machine, reluctantly.", "The mouse falls over. Mistrial."),
              ("conversation", "banter"), "Tiny Court Gavel"),
        Scene("glitch-portal", "chaos", "Glitch Portal", 35,
              "A harmless pretend arcade portal is leaking glitchy pixel cats.",
              ("Guide them into a virtual basket", "Solve the pixel-pattern puzzle"),
              ("Every virtual cat finds a place to nap.", "The portal displays a smiling paw print."),
              ("care", "play"), "Pixel Paw Charm"),
        Scene("sushi-tax", "sushi", "Sushi Tax", 0,
              "Curse demands a purely imaginary sushi tribute. No real items or credits are taken.",
              ("Offer a pretend tuna roll", "Negotiate using a paper coupon"),
              ("Curse pronounces you a respectable snack provider.", "The cat council accepts the coupon, after much grumbling."),
              ("care", "banter"), "Sushi Tax Receipt"),
        Scene("missing-sushi", "sushi", "The Missing Sushi Tray", 15,
              "The fictional tuna counter is empty. Curse insists someone has committed a grave offense.",
              ("Follow the paper crumbs", "Question an imaginary robot chef"),
              ("The tray is found in Curse's own basket.", "The chef produces a spare tray with a tiny bow."),
              ("play", "conversation"), "Silver Chopsticks"),
        Scene("sushi-hunt", "sushi", "The Legendary Snack Hunt", 35,
              "A fictional sushi treasure map spells out a secret recipe.",
              ("Solve the fish-shaped puzzle", "Build a decorative paper sushi tower"),
              ("Curse grudgingly approves your mastery.", "He declares it a priceless monument to tuna."),
              ("play", "care"), "Golden Sushi Platter"),
        Scene("suspicious-deal", "co-conspirator", "Suspicious Deal", 0,
              "Curse offers a harmless mystery: decode an imaginary receipt or inspect an empty box.",
              ("Decode the receipt", "Inspect the box"),
              ("The message reads: 'Bring snacks next time.'", "A paper paw print is the only evidence."),
              ("conversation", "play"), "Sealed Paw Envelope"),
        Scene("fortune-cookie", "co-conspirator", "Fortune Cookie Cipher", 15,
              "Curse slides an imaginary fortune cookie toward you and refuses to explain.",
              ("Read the coded fortune", "Ask for a second cryptic clue"),
              ("The decoded fortune promises an excellent nap.", "The new clue simply says: 'Under the cushion.'"),
              ("play", "conversation"), "Cat Cipher Wheel"),
        Scene("midnight-heist", "co-conspirator", "Midnight Prop Heist", 35,
              "Grimm, Bloom and Curse stage an imaginary heist for a toy crown.",
              ("Guide the squad through a riddle maze", "Talk the cardboard guard into joining the party"),
              ("The squad wins the crown fairly and takes a silly group photo.", "The guard turns out to be Bloom in costume."),
              ("play", "conversation"), "Miniature Crown"),
    ),
}


def get_branch(persona, slug):
    return next((branch for branch in BRANCHES[persona] if branch.slug == slug), None)


def get_scene(persona, slug):
    return next((scene for scene in SCENES[persona] if scene.slug == slug), None)


def branch_progress(persona, affinity, scenes):
    """Earn branch badges from actual completed scenes, never mere selection."""
    badges = {}
    for branch in BRANCHES[persona]:
        count = sum(scene.slug in scenes for scene in SCENES[persona] if scene.branch == branch.slug)
        badges[branch.slug] = tuple(badge for index, (threshold, badge) in
                                    enumerate(zip((15, 35, 70), branch.badges), 1)
                                    if affinity >= threshold and count >= index)
    return badges


def persona_title(persona, affinity):
    return PERSONA_BASE[persona][3 if affinity >= 100 else 2 if affinity >= 15 else 1 if affinity >= 5 else 0]
