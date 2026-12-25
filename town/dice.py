"""Dice for coins, at the night market and on days off. The code rolls, so nobody can cheat, and it is pure chance."""
from town import fires, mind, prompts as p, supper
from town.weather import day_luck
from town.work import after_shares, trade, would_go_hungry
from town.world import MOST_STAKE, in_coins

DICE, NOBODY = "dice", "nobody"
MOST_GAMES = 3          # per person in one day
SET_ASIDE = 3           # coins kept for each food or timber still missing; the store asks 1
PLENTY = 2              # the store must hold this many times what the whole town still lacks
PLAYED = "Played dice with"


def players(day, name: str) -> list:
    """Whom they could ask to play now. Empty if they cannot play themselves. Others are listed even if they turn out to have
    nothing to stake, because what people own is private."""
    def free(who):
        return day.games.count(who) < MOST_GAMES
    return [n for n in day.town.names() if n != name and free(n)] if free(name) and most_to_lose(day.town, name) else []


def most_to_lose(town, name: str) -> int:
    """The largest stake: only what is left after setting aside the coins for tonight's supper.
    It leaves a wide margin rather than a guarantee: 3 coins for each thing they lack, and only while the store holds twice what the whole town lacks."""
    if {*fires.around(town, name)} & {*would_go_hungry(town)}:
        return 0
    later = after_shares(town)      # the law takes its share first, and that can change who feeds a child
    lacking = supper.shortage(later, name)
    if any(PLENTY * _wanted(later, item) > later.store.get(item, 0) for item in lacking):
        return 0            # others may be served first, and then only a neighbour could help, at any price
    return max(0, min(MOST_STAKE, town.person(name).items.get("coins", 0) - SET_ASIDE * sum(lacking.values())))


def supper_coins(town, name: str) -> int:
    """What someone should keep to buy what they still lack for tonight's supper."""
    return SET_ASIDE * sum(supper.shortage(after_shares(town), name).values())


def _wanted(town, item: str) -> int:
    return sum(supper.shortage(town, n).get(item, 0) for n in town.names())


def check(day, name: str, other: str, stake: int):
    """Refuse a game that cannot be played, so that they get to choose again."""
    most = most_to_lose(day.town, name)
    if other not in players(day, name):
        raise ValueError(f"{other} cannot play dice with you now, so choose someone else or do something else")
    if not 1 <= stake <= most:
        raise ValueError(f"to play dice you must stake from 1 to {in_coins(most)}")


def play(day, name: str, other: str, stake: int, said: str) -> bool:
    """One person asks another for a game. Returns whether they played. Call `check` first."""
    day._public("speech", name, f"(to {other}) {said}")
    asked, stake = stake, min(stake, most_to_lose(day.town, other))
    question = p.dice_question(day.town.person(other), name, asked, stake, said)
    fields = {"speech": p.TEXT, "accept": p.YES_NO if stake else p.choice(["no"])}      # they say no in their own words, so nobody learns that they had to
    reply = day._turn(day._as(other), question, fields, lambda r: {**r, "speech": day.clean(r["speech"]) or "(says nothing)"}, otherwise={"speech": "(no answer)", "accept": "no"})
    if not stake or reply["accept"] != "yes":
        day._public("refusal", other, f"{name} asked to play dice for {in_coins(asked)} each. {other} refused: {reply['speech']}")
        return False
    day._public("speech", other, f"(to {name}) {reply['speech']}")
    rolls, ties = _roll(day_luck(day.town.seed, day.day, f"dice-{len(day.games)}-{name}-{other}"))
    winner, loser = (name, other) if rolls[0] > rolls[1] else (other, name)
    day.games += [name, other]
    day.town = trade(day.town, loser, winner, {"coins": stake}, {})
    _feel(day, winner, loser, stake)
    again = f"after {'a tie' if ties == 1 else f'{ties} ties'}, " if ties else ""
    day._public(DICE, name, f"{name} and {other} play dice for {in_coins(stake)} each. {again.capitalize()}{name} rolls {rolls[0]} and {other} rolls {rolls[1]}. "
                            f"{winner} wins {in_coins(stake)} from {loser}.",
                {"players": [name, other], "rolls": list(rolls), "stake": stake, "winner": winner, "loser": loser})
    day.changes.append(f"{winner} won {in_coins(stake)} from {loser} at dice")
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
    for one, two in ((winner, loser), (loser, winner)):     # first, because good company cheers people up
        mind.company(day.town, one, two, PLAYED)
    mind.react(minds[winner], day.day, "dice", happiness=6 + stake, pride=4 + stake)
    mind.react(minds[loser], day.day, "dice", frustration=6 + stake, sadness=stake, happiness=-10 - stake)
