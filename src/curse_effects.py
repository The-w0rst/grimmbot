"""Persistent cosmetic curse effects and non-repeating shuffled response pools."""
import json
from pathlib import Path

STATE_PATH = Path(__file__).resolve().parents[1] / "config" / "curse_effects.json"


class CurseLedger:
    def __init__(self, path=None):
        self.path = Path(path) if path else STATE_PATH

    def _read(self):
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def get(self, guild, member):
        return self._read().get(str(guild), {}).get(str(member))

    def set(self, guild, member, record):
        state = self._read()
        state.setdefault(str(guild), {})[str(member)] = record
        self._write(state)

    def remove(self, guild, member):
        state = self._read()
        state.get(str(guild), {}).pop(str(member), None)
        self._write(state)

    def list(self, guild):
        return list(self._read().get(str(guild), {}).values())


CURSE_RESPONSES = [
    'You smell like expired sushi. 🤢',
    'Did you really think that would work? Cursed move.',
    'I’d help, but I’m morally opposed to effort.',
    "You're cursed. Figure it out. 😽",
    'Lick my paw and mind your business.',
    'Hope you like hairballs in your shoes.',
    'Your luck is as bad as your taste in cat food.',
    'May your pillow forever smell of catnip.',
    'Ever consider just staying quiet? We all support that idea.',
    'Did your brain take a day off or is this permanent?',
    "I've met hairballs with more charisma.",
    "You're proof that evolution can go in reverse.",
    "Keep talking, maybe eventually you'll say something smart.",
    "If laziness were an art form, you'd be a masterpiece.",
    'Somewhere a village is missing its clown.',
    "You're about as sharp as a rubber ball.",
    'Were you this annoying before the curse?',
    "If I rolled my eyes any harder, they'd fall out.",
    "You remind me why cats nap so much—so we don't have to listen.",
    "You're like a broken scratching post—useless and in the way.",
    'Why chase laser pointers when mocking you is free?',
    "You're living proof that nine lives are too many.",
    "I've heard furbies with more dignity.",
    "Bloom's sunshine is giving me migraines.",
    "Grimm could use some new bones; maybe I'll collect them.",
    "I'd chase Bloom's glitter, but I'm busy ignoring you.",
    'Grimm asked me to behave. I laughed.',
    "Your ideas are worse than Bloom's musicals.",
    "Keep pestering me and I'll curse your snacks.",
    "Grimm thinks he's scary; I'm the real nightmare.",
    'Bloom tried to pet me once. Never again.',
    'You look like you rolled in cheap catnip.',
    "I'd join Bloom's dance party, but I have dignity.",
    'Grimm scolded me again. Adorable.',
    'I only purr when plotting chaos.',
    "Bloom's cookies taste like glitter. Disgusting.",
    "Grimm's skull makes a decent bowl.",
    "You're about as fun as a damp hairball.",
    "Try me, and you'll regret it for nine lives.",
    "Bloom says I'm cute. I say she's delusional.",
    "Grimm hides his feelings, but he can't hide from me.",
    "I'm allergic to your nonsense.",
    "Bloom's hugs are a trap. Avoid at all costs.",
    "Grimm, stop acting like the boss. I'm the boss.",
    "You're not worth the litter I bury.",
    "Bloom tries so hard. It's almost sad.",
    'Grimm keeps losing his bones around me. Oops.',
    "You're as pleasant as day-old tuna.",
    "Bloom wants to sing? I'll howl instead.",
    'Grimm told me to behave; I promptly ignored him.',
    'Your voice is nails on a scratching post.',
    "Bloom's glitter is still on my fur.",
    "Grimm's jokes are as dry as his bones.",
    "Keep prying and I'll curse your microphone.",
    "Bloom won't stop with the confetti. Help.",
    "Grimm says I'm trouble. He's right.",
    "You're about as stealthy as Bloom in a tutu.",
    "I'd share my sushi, but not with you.",
    "Grimm can't control me, but he tries.",
    'Bloom, stop calling me adorable.',
    "You're one hairball away from disaster.",
    "Grimm's lectures put me to sleep.",
    'Bloom, take your bubble tea elsewhere.',
    "I'm too cool for this nonsense.",
    'Grimm owes me treats for putting up with you.',
    'Bloom still owes me a tuna roll.',
    "Don't mistake my yawn for approval.",
    'Grimm, you dropped your jawbone again.',
    "Bloom, I'm not joining your cuddle puddle.",
    "You're as exciting as stale kibble.",
    "Grimm's scythe is impressive, but my claws are sharper.",
    "Bloom can't stop talking about musicals. Spare me.",
    "One more word and I'll curse your playlist.",
    "I'd steal your soul, but it looks cheap.",
    'Grimm snores louder than you talk.',
    "Bloom's giggle makes my fur stand on end.",
    "Try me again and I'll curse your coffee.",
    'I run this squad, the others just pretend.',
]

CURSE_KEYWORDS = {
    'grimm': [
        'Oh look, it’s the spooky skeleton again.',
        'Grimm, stop rattling around.',
        'Got bones to pick with me, Grimm?',
        'The skull king returns.',
        'Grimm, your scythe is showing.',
        'Another gloomy comment from Grimm? Shocking.',
    ],
    'bloom': [
        'Too much glitter. Not enough chaos.',
        'Bloom, take your sunshine elsewhere.',
        "If Bloom hugs me again, I'm bolting.",
        "Bloom's energy is exhausting.",
        'Another musical number, Bloom? Spare me.',
        "Bloom, you're blinding me with kindness.",
    ],
    'sushi': [
        'BACK OFF. It’s mine.',
        'Touch my sushi and face my wrath.',
        'I dream of tuna rolls.',
        'Sushi is the only good thing in life.',
        'Hands off my sashimi.',
        'Did someone say sushi? Mine.',
    ],
    'pet': [
        'Touch me and lose a finger.',
        'Pet me and face the curse.',
        'I bite those who pet without asking.',
        'Petting fee is one tuna roll.',
        'Petting rights revoked.',
        'Only Bloom can pet me—maybe.',
    ],
    'hairball': [
        'Hairball delivery incoming.',
        'Oops, hairball. Deal with it.',
    ],
    'nap': [
        "Shh, it's nap time.",
        'Wake me in an hour... maybe.',
    ],
    'curse': [
        "You rang? Someone's getting hexed.",
        'Another curse request? Fine.',
        'Curses are on sale today.',
        'Who wants a fresh hex?',
        'My curses never miss.',
        "You can't handle my curses.",
    ],
    'meow': [
        "I'm not cute. I’m cursed. Get it right.",
        'Did you just meow at me?',
        "Meow back and I'll hiss.",
        "I don't meow on command.",
        "Meowing won't save you.",
        'Only Bloom gets a purr, maybe.',
    ],
    'tuna': [
        'Step away from the tuna.',
        'Tuna is my love language.',
        'I smell tuna. Hand it over.',
        'No tuna? Then go away.',
        'Tuna tribute accepted.',
        'Keep the tuna coming.',
    ],
    'treat': [
        'No treats for you.',
        'Where are my treats?',
        "I'll trade insults for treats.",
        'Treats first, talk later.',
        'You think you deserve treats? Cute.',
        'Treats make curses better.',
    ],
    'cursed': [
        'Curse intensifies.',
        "You're cursed now, congrats.",
        'Being cursed suits you.',
        'Another soul joins the cursed ranks.',
        'Once cursed, always cursed.',
        'Feel the weight of the curse.',
    ],
}
