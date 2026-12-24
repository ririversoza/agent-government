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


def nature(traits: dict) -> str:
    """The traits furthest from the middle, strongest first."""
    known = [name for name in NATURE if name in traits]
    strongest = sorted(known, key=lambda name: -abs(traits[name] - 50))[:STRONGEST]
    return " ".join(NATURE[name][traits[name] < 50] for name in strongest)


def nature_of(town, name: str) -> str:
    return nature(town.society.get("minds", {}).get(name, {}).get("innate", {}))
