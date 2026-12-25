"""Fevers and plagues. Both start at dawn, so everyone hears who is ill before a night can hurt them."""
from dataclasses import dataclass, replace

from town.weather import day_luck

FEVER, PLAGUE = "fever", "plague"
SAFE_AFTER_PLAGUE = 40       # days before the same person can catch it again
QUIET_DAYS = 20              # after a plague begins, no new one comes by chance for this long
CHANCE_OF_PLAGUE = 1 / 40    # a day, after that
CHANCE_OF_FEVER = 1 / 60     # a day for each person; double for the weak, and in foul weather without a shelter
CATCH_AT_HOME, CATCH_IN_TOWN, MOST_IN_TOWN = 0.4, 0.05, 0.3      # a day; in town it is for each ill person
FOUL_WEATHER = ("storm", "frost", "flood")
WEAK_BELOW = 5
CARE = 2                     # nights taken off an illness by someone who is not a doctor
CALLED_PLAGUE_STRIKES = 2    # people who fall ill at once when the clerk calls a plague


@dataclass(frozen=True)
class Illness:
    nights: int
    harm: int                # health lost each night
    called: str


ILLNESSES = {FEVER: Illness(3, 1, "a fever"), PLAGUE: Illness(4, 2, "the plague")}


def fall_ill(person, illness: str):
    return replace(person, ill=illness, ill_nights=ILLNESSES[illness].nights)


def _shorten(person, nights: int, day: int):
    left = max(0, person.ill_nights - nights)
    if left:
        return replace(person, ill_nights=left)
    safe = day + SAFE_AFTER_PLAGUE if person.ill == PLAGUE else person.plague_safe_until
    return replace(person, ill="", ill_nights=0, plague_safe_until=safe)


def treat(person, by_doctor: bool, day: int):
    """One herb. A doctor cures; anyone else only shortens it."""
    return _shorten(person, person.ill_nights if by_doctor else CARE, day) if person.ill else person


def night_passes(person, day: int):
    return _shorten(person, 1, day) if person.ill else person


def call_plague(town, day: int):
    """The clerk's hidden choice."""
    return replace(town, plagues=tuple(sorted({*(d for d in town.plagues if d >= town.day), day})))


def _catches_plague(town, person, ill: set, luck) -> bool:
    if person.partner in ill and luck.random() < CATCH_AT_HOME:
        return True
    return luck.random() < min(MOST_IN_TOWN, CATCH_IN_TOWN * len(ill))


def _fever_chance(town, person) -> float:
    exposed = town.weather in FOUL_WEATHER and not person.shelter
    return CHANCE_OF_FEVER * (2 if exposed or person.health < WEAK_BELOW else 1)


def can_catch_plague(person, day: int) -> bool:
    return person.ill != PLAGUE and person.plague_safe_until <= day


def dawn(town, day: int) -> tuple:
    """Who wakes up ill today. Returns (town, their names). The same day always goes the same way."""
    luck = day_luck(town.seed, day, "sickness")
    could_catch = [p.name for p in town.people if can_catch_plague(p, day)]
    ill = {p.name for p in town.people if p.ill == PLAGUE}
    struck = {name: PLAGUE for name in could_catch if ill and _catches_plague(town, town.person(name), ill, luck)}
    called = day in town.plagues
    by_chance = not ill and day > town.last_plague + QUIET_DAYS and luck.random() < CHANCE_OF_PLAGUE
    fresh = [name for name in could_catch if name not in struck]
    if fresh and (called or by_chance):
        first = luck.sample(fresh, min(len(fresh), CALLED_PLAGUE_STRIKES if called else 1))
        struck |= dict.fromkeys(first, PLAGUE)
        town = replace(town, last_plague=day)
    for person in town.people:
        if not person.ill and person.name not in struck and luck.random() < _fever_chance(town, person):
            struck[person.name] = FEVER
    for name, illness in struck.items():
        town = town.with_person(fall_ill(town.person(name), illness))
    return replace(town, plagues=tuple(d for d in town.plagues if d > day)), [n for n in town.names() if n in struck]


def looks(person) -> str:
    """How well someone seems, as anyone in town can see."""
    seems = "healthy" if person.health >= 7 else "weak" if person.health >= 4 else "close to death"
    return (f"ill with {ILLNESSES[person.ill].called}" + ("" if seems == "healthy" else f" and {seems}")) if person.ill else seems
