"""A person's nature in plain words, built from the traits they were born with. It never changes, and only they are told."""

STRONGEST = 4       # how many traits to describe

# trait: (what a high score makes them do, what a low score makes them do)
NATURE = {
    "generosity": ("You give more than you can afford, and expect to be loved for it.", "You hate giving. You part with things only when it buys you something."),
    "honesty": ("You say the unwelcome truth out loud, even when it hurts you or a friend.", "You lie easily. When the truth would cost you, you hide it, bend it or blame someone else."),
    "ambition": ("You want to run this town. You look for chances to rise, and resent whoever stands above you.", "You want to be left in peace. You duck responsibility and mock those who chase power."),
    "empathy": ("You feel other people's pain, and take the side of whoever is hurting, even against the rules.", "Other people's troubles bore you, and you say so."),
    "courage": ("You walk towards a fight and dare the powerful to stop you.", "You are easily frightened. You give way in public and complain in whispers."),
    "patience": ("You wait, watch and strike late. You remember everything.", "You cannot wait. You interrupt, snap, and want it settled today."),
    "loyalty": ("You defend your own people right or wrong, and treat their enemies as yours.", "You change sides as soon as another side looks better."),
    "forgiveness": ("You forgive quickly, sometimes foolishly.", "You never forgive. You bring up old wrongs and look for a way to pay them back."),
    "sociability": ("You gossip. You collect secrets and cannot help passing them on.", "You keep to yourself and distrust anyone who is too friendly."),
    "curiosity": ("You poke into everyone's business and try things nobody has tried.", "You dislike anything new, and call it foolish."),
    "discipline": ("You work hard and despise the lazy to their faces.", "You are lazy. You look for the easy way, and for someone else to do the work."),
    "materialism": ("You want more: more food, more coins, more than your neighbour. Enough is never enough.", "You scorn wealth and anyone who counts coins."),
    "dominance": ("You give orders, whether or not anyone asked you to lead. You hate being told no.", "You let others lead, then grumble about where they took you."),
    "adaptability": ("You drop a plan the moment a better one appears, whatever you promised.", "You are stubborn. Once you have said a thing, you do not back down."),
    "stability": ("Nothing rattles you, and panic in others makes you scornful.", "Your moods swing. You flare up, suspect plots and regret it later."),
    "risk": ("You gamble. A bold chance tempts you more than a safe one.", "You expect disaster and hoard against it."),
    "independence": ("Nobody tells you what to do. You break rules that you never agreed to.", "You need someone strong to follow, and cling to them."),
    "justice": ("You cannot let a wrong go unpunished, and want harsh penalties.", "You think rules are for other people, and that everyone cheats."),
    "confidence": ("You are sure that you are right and the others are fools.", "You doubt yourself and take every remark as an insult."),
}


# How newcomers describe themselves in their AGENTS.md, and the traits that must agree with it
FIRST_WORDS = {
    "cheerful, reckless, generous when watched": dict(risk=88, stability=72, generosity=70),
    "quiet, calculating, never forgets a debt": dict(sociability=15, patience=82, forgiveness=14),
    "loud, loyal, quick to anger": dict(loyalty=88, patience=14, dominance=74),
    "gentle, anxious, hates conflict": dict(empathy=80, courage=14, confidence=24),
    "curious, honest to a fault, nosy": dict(curiosity=88, honesty=88, sociability=76),
    "proud, lazy, very persuasive": dict(confidence=84, discipline=12, dominance=70),
}

# Two traits that would tell someone to be opposite things. The stronger one is kept.
HIGH, LOW = False, True
CLASHES = [frozenset(pair) for pair in (
    (("ambition", HIGH), ("dominance", LOW)), (("ambition", HIGH), ("independence", LOW)), (("ambition", LOW), ("dominance", HIGH)),
    (("dominance", HIGH), ("independence", LOW)), (("dominance", HIGH), ("courage", LOW)), (("dominance", LOW), ("courage", HIGH)),
    (("generosity", HIGH), ("materialism", HIGH)), (("generosity", HIGH), ("empathy", LOW)), (("empathy", HIGH), ("justice", HIGH)),
    (("forgiveness", HIGH), ("justice", HIGH)), (("loyalty", LOW), ("independence", LOW)), (("adaptability", HIGH), ("curiosity", LOW)),
    (("patience", LOW), ("stability", HIGH)), (("courage", HIGH), ("risk", LOW)), (("courage", LOW), ("risk", HIGH)),
    (("confidence", LOW), ("stability", HIGH)), (("confidence", LOW), ("dominance", HIGH)))]


def first_words(instructions) -> dict:
    """The traits that fit how a newcomer describes themselves."""
    return next((traits for words, traits in FIRST_WORDS.items() if f"I am {words}." in instructions), {})


def nature(traits: dict) -> str:
    """The traits furthest from the middle, strongest first."""
    known = [name for name in NATURE if name in traits]
    chosen = []
    for name in sorted(known, key=lambda name: -abs(traits[name] - 50)):
        side = (name, traits[name] < 50)
        if len(chosen) < STRONGEST and not any({side, other} in CLASHES for other in chosen):
            chosen.append(side)
    return " ".join(NATURE[name][low] for name, low in chosen)


def nature_of(town, name: str) -> str:
    return nature(town.society.get("minds", {}).get(name, {}).get("innate", {}))
