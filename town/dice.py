"""Dice for coins, at the night market and on days off. The code rolls, so nobody can cheat, and it is pure chance."""
from dataclasses import replace

from town import mind, prompts as p
from town.weather import day_luck
from town.work import trade, would_go_hungry
from town.world import MOST_STAKE, listing

DICE, NOBODY = "dice", "nobody"
MOST_GAMES = 3          # per person in one day
PLAYED = "Played dice with"


def players(day, name: str) -> list:
    """Whom they could ask to play now. Empty if they cannot play themselves."""
    def free(who):
        return day.games.count(who) < MOST_GAMES and day.town.person(who).items.get("coins", 0) > 0
    return [n for n in day.town.names() if n != name and free(n)] if free(name) else []


def most_to_lose(town, name: str) -> int:
    """The largest stake that costs nobody their supper tonight. Many buy it from the common store with their last coins."""
    person, hungry = town.person(name), {*would_go_hungry(town)}
    owned = person.items.get("coins", 0)
    def safe(stake):
        return {*would_go_hungry(town.with_person(replace(person, items={**person.items, "coins": owned - stake})))} <= hungry
    return next((n for n in range(min(MOST_STAKE, owned), 0, -1) if safe(n)), 0)


def check(day, name: str, other: str, stake: int):
    """Refuse a game that cannot be played, so that they get to choose again."""
    if other not in players(day, name):
        raise ValueError(f"{other} cannot play dice with you now, so choose someone else or do something else")
    if stake < 1:
        raise ValueError("a game of dice needs a stake of at least 1 coin")
    most = most_to_lose(day.town, name)
    if stake > most:
        raise ValueError(f"you can stake at most {listing({'coins': most})}, because the rest is not there or is needed for supper tonight" if most
                         else "you need your coins for supper tonight, so you cannot play dice")
    if not most_to_lose(day.town, other):
        raise ValueError(f"{other} has no coins to spare for dice tonight, so choose someone else or do something else")


def play(day, name: str, other: str, stake: int, said: str) -> bool:
    """One person asks another for a game. Returns whether they played. Call `check` first."""
    day._public("speech", name, f"(to {other}) {said}")
    asked, stake = stake, min(stake, most_to_lose(day.town, other))
    reply = day._turn(day._as(other), p.dice_question(day.town.person(other), name, asked, stake, said), {"speech": p.TEXT, "accept": p.YES_NO}, day._own_words(other))
    if not reply:
        return False
    if reply["accept"] != "yes":
        day._public("refusal", other, f"{name} asked to play dice for {listing({'coins': asked})} each. {other} refused: {reply['speech']}")
        return False
    day._public("speech", other, f"(to {name}) {reply['speech']}")
    rolls, ties = _roll(day_luck(day.town.seed, day.day, f"dice-{len(day.games)}-{name}-{other}"))
    winner, loser = (name, other) if rolls[0] > rolls[1] else (other, name)
    day.games += [name, other]
    day.town = trade(day.town, loser, winner, {"coins": stake}, {})
    _feel(day, winner, loser, stake)
    again = f"after {'a tie' if ties == 1 else f'{ties} ties'}, " if ties else ""
    day._public(DICE, name, f"{name} and {other} play dice for {listing({'coins': stake})} each. {again.capitalize()}{name} rolls {rolls[0]} and {other} rolls {rolls[1]}. "
                            f"{winner} wins {listing({'coins': stake})} from {loser}.",
                {"players": [name, other], "rolls": list(rolls), "stake": stake, "winner": winner, "loser": loser})
    day.changes.append(f"{winner} won {listing({'coins': stake})} from {loser} at dice")
    return True


def _roll(luck) -> tuple:
    """Two dice each, and again after a tie. Returns (both totals, how many ties)."""
    ties = 0
    while True:
        rolls = tuple(luck.randint(1, 6) + luck.randint(1, 6) for _ in range(2))
        if rolls[0] != rolls[1]:
            return rolls, ties
        ties += 1


def _feel(day, winner: str, loser: str, stake: int):
    minds = day.town.society["minds"]
    mind.react(minds[winner], day.day, "dice", happiness=6 + stake, pride=4 + stake)
    mind.react(minds[loser], day.day, "dice", frustration=6 + stake, sadness=stake)
    for one, two in ((winner, loser), (loser, winner)):
        mind.company(day.town, one, two, PLAYED)
