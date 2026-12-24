"""Friends and grudges: how one person feels about another, and why. Only that person knows."""
from dataclasses import replace

from town.world import Person, Town, tidy

STRONGEST, LONGEST_WHY = 5, 100
WORDS = ((3, "trust deeply"), (1, "like"), (0, "are unsure about"), (-2, "distrust"), (-STRONGEST, "resent"))
FEELINGS = {"no change": 0, "trust more": 1, "trust less": -1}


def feel(town: Town, name: str, about: str, change: int, why: str) -> Town:
    """Move one person's feeling about another. Does nothing if either is not here."""
    person = town.person(name)
    if not person or not change or about == name or about not in town.names():
        return town
    from town.mind import change as update_bond
    update_bond(town, name, about, change, why)
    score = max(-STRONGEST, min(STRONGEST, person.ties.get(about, (0, ""))[0] + change))
    return town.with_person(replace(person, ties={**person.ties, about: (score, tidy(why)[:LONGEST_WHY])}))


def feelings(person: Person, here: list) -> str:
    """How this person feels about everyone still in the town, in words."""
    return " ".join(f"You {next(word for least, word in WORDS if score >= least)} {name}: {why}."
                    for name, (score, why) in person.ties.items() if name in here)
